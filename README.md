# 🐇 EasterBunny

A distributed **Slack app** that hides "Easter eggs" in Slack channels. It posts a
message, animates it by cycling through emoji via message edits, then swaps it for a
button. Whoever clicks the button first "discovers" the egg; the app home shows each
user how many they've found. Eggs are hidden **manually** (admin UI) or on an
**automatic schedule**.

The whole thing runs **serverless on AWS** and is defined end-to-end with
**OpenTofu** (an open-source Terraform), so you can stand up your own copy from scratch.

> **Already live at [easterbunny.co.za](https://easterbunny.co.za).** You can just install
> the hosted app from there — you don't need to deploy anything. Self-hosting to your own
> AWS account (below) is only necessary if you'd rather not have egg data flow through the
> public instance, i.e. for privacy or data-residency reasons.

> **Stack:** Python 3.13 Lambda (`slack_sdk`), DynamoDB, API Gateway, EventBridge +
> EventBridge Scheduler, and a static marketing site on S3 + CloudFront. Secrets live in
> SSM Parameter Store and are read at runtime — none are ever committed. See
> [`infra/README.md`](infra/README.md) for the deep dive on the infrastructure.

---

## Repository layout

| Path | Contents |
|------|----------|
| `src/` | Application source (the Lambda) |
| `infra/` | OpenTofu configuration — the entire AWS stack |
| `static/` | Marketing / post-install pages + images, served from S3 + CloudFront |
| `deploy.sh` | One-shot build + `tofu apply` + CloudFront invalidation |
| `CLAUDE.md` | Notes for working in this repo with AI/dev tooling |

## Application source (`src/`)

A single Lambda; every request and trigger is routed through `lambda_handler`.

| File | Responsibility |
|------|----------------|
| `lambda_function.py` | Entry point / router. Dispatches on event shape: `testing`, `ad_hoc`, `cron`, or HTTP `path`. |
| `slack_auth.py` | OAuth install (`register_team`), Slack request signature verification, challenge handling. |
| `slack_events.py` | Events API: `app_home_opened` (renders home + found-egg count), `app_uninstalled`. |
| `slack_interactivity.py` | Interactivity: button clicks & modal submissions (hide egg, manage admins, manage auto-egg channels/rates, discover egg). |
| `easter_eggs.py` | Core game logic: hide, discover, ad-hoc hide, schedule generation, auto-bunny processing. |
| `dynamodb.py` | All DynamoDB access + Fernet token encrypt/decrypt. |
| `config.py` | Runtime secret loader — one batched `get_parameters_by_path` for all `/easterbunny/*` per cold start, cached per container. |
| `constant.py` | Slack Block Kit view/modal builders; emoji list + static asset base from env. |

## Architecture

```
   easterbunny.co.za / static.easterbunny.co.za        api.easterbunny.co.za
                    │                                            │
              CloudFront                                 API Gateway REST (regional,
                    │  (OAC)                              AWS_PROXY, stage prod)
                    ▼                                            │
        S3 (private static bucket)          GET /slackauth  POST /slackevents  POST /slackinteractivity
        index.html, installed.html,                         │
        img/*                                               ▼
                                                   Lambda: easterbunny  ────────┐ (self-invokes async
                                                    (python3.13, 256MB, 60s)    │  for long egg-hiding)
                                                        ▲   ▲   │  secrets/SSM  └──► Lambda (async)
             EventBridge rules (seed)  ─────────────────┤   │   ▼
               schedule_easter_eggs_hour ───────────────┤   │  DynamoDB:  easterbunny_teams
               schedule_easter_eggs_day  ───────────────┤   │             easterbunny_eggs
               schedule_easter_eggs_week ───────────────┘   │
                                                            │
             EventBridge Scheduler (one-off, self-deleting) │
               egg-<team>-<uuid>  at(T) ────────────────────┘  (one per auto-egg; created
                                                                by schedule_eggs, fires once)
```

### Request / trigger flows

- **Install (OAuth):** `index.html` → Slack OAuth → `GET /slackauth?code&state` →
  `register_team()` exchanges the code, encrypts the bot token (Fernet), writes the team
  record → redirects to `/installed`.
- **App home opened** (`POST /slackevents`): renders admin controls (if admin) + the
  user's found-egg count/leaderboard image.
- **Hide an egg manually:** admin clicks *Hide egg* → channel-picker modal → submission
  posts the starter emoji, writes an egg record (`status=new`), then **async self-invokes**
  the hide routine (which sleeps 5–10s between emoji edits, so it can't run inline).
- **Discover an egg:** button click → `discover_easter_egg()` marks it `discovered`,
  records `found_by`, shows a modal, deletes the message. Race-safe via a status check.
- **Automatic eggs:**
  - `schedule_easter_eggs_{hour,day,week}` EventBridge rules fire on cron with
    `{"cron": "..."}`. `schedule_eggs()` queries enabled teams with `eggs_per_{period} > 0`
    and, for each egg, creates **one one-off EventBridge Scheduler** entry (`at(T)`, random
    `T` in the window) in the `easterbunny` schedule group, targeting the Lambda with
    `{"ad_hoc": true, "team_id": ...}`.
  - Each schedule fires exactly once at `T`, invokes the `ad_hoc` hide, then **self-deletes**
    (`ActionAfterCompletion=DELETE`). No polling loop and no schedules table — AWS holds the
    timer.

### Data model (DynamoDB)

| Table | Keys | Notable attrs / index |
|-------|------|-----------------------|
| `easterbunny_teams` | PK `team_id` | `token` (Fernet-encrypted), `bot_user_id`, `team_name`, `status`, `enabled_flag`, `admins` (L), `channels` (L), `eggs_per_hour/day/week` (N). GSI **`enabled-index`** (sparse, HASH `enabled_flag`, projects `eggs_per_*`) → the cron queries enabled teams instead of scanning. |
| `easterbunny_eggs` | PK `team_id`, SK `egg_id` (`channel#ts#thread_ts`) | `status` (new/hiding/hidden/discovered), `found_by`. GSI **`found_by-index`** (sparse, `KEYS_ONLY`) — used only for a `Select=COUNT` leaderboard count. |

Both tables are **on-demand** (`PAY_PER_REQUEST`) — cheapest at low/spiky volume, no
throttling. Every hot-path access is a point-read or single-partition query (no scans).

## Deploy it to your own AWS account

You'll need: an AWS account + credentials, [OpenTofu](https://opentofu.org/) (`tofu`),
the AWS CLI, Python 3 with `pip`, and a Slack app.

> **Terraform is run with `tofu`, never `terraform`** in this repo — the syntax is
> identical (`tofu init`, `tofu plan`, `tofu apply`).

### 1. Prerequisites

- **A Route 53 hosted zone you control** for the domain you want to use. This stack
  looks the zone up by name (it does *not* create it) and adds records to it.
- **A Slack app** (create one at <https://api.slack.com/apps>). You'll fill in its
  URLs after the first deploy (step 5). Note its **Client ID**, **Client Secret**,
  **Signing Secret**, and (after install) the **Bot User OAuth Token**.

### 2. Point the config at your domain

Defaults live in `infra/variables.tf` (domains default to `easterbunny.co.za`). Override
them for your own domain — create `infra/terraform.tfvars` (gitignored) with:

```hcl
aws_profile       = "default"                 # your AWS CLI profile name
root_domain       = "example.com"
static_domain     = "static.example.com"
api_domain        = "api.example.com"
route53_zone_name = "example.com"             # an existing hosted zone
slack_client_id   = "your-slack-client-id"    # also shown on the homepage
```

You can also tune the emoji sequence, list caps, and abuse/cost controls there.
The public Slack "Add to Slack" button URL is in `static/index.html` — update its
`client_id` to match your app.

### 3. Deploy the infrastructure

```bash
cd infra

# a. Build the Lambda package (pip deps + app source). Needs internet for pip.
./build.sh

# b. Create the remote-state backend (run once). Uses local state to bootstrap
#    an S3 state bucket + DynamoDB lock table.
cd bootstrap && tofu init && tofu apply && cd ..

# c. Init against the S3 backend and apply the full stack.
#    ACM/DNS validation can take a few minutes on the first apply.
tofu init
tofu apply
```

> The `profile` in the state backend (`infra/versions.tf`) and bootstrap
> (`infra/bootstrap/main.tf`) is hardcoded to `default` — backend blocks can't use
> variables, so edit those two files if your CLI profile has a different name.

### 4. Set the secrets

The apply above creates the SSM parameters with the value `PLACEHOLDER` — the Lambda
comes up but Slack calls won't work until you set real values. Secrets never go into
Terraform state or any tracked file.

```bash
cd infra
cp set-secrets.sh.example set-secrets.sh   # set-secrets.sh is gitignored
# edit set-secrets.sh and fill in the real values
./set-secrets.sh
```

They go live on the Lambda's next cold start — no redeploy needed. To rotate a secret,
edit the value and re-run the script.

### 5. Wire up the Slack app

Run `tofu -chdir=infra output` to get the endpoint URLs, then in your Slack app config:

- **OAuth & Permissions → Redirect URL:** `slack_oauth_redirect_url`
- **Event Subscriptions → Request URL:** `slack_events_url`
- **Interactivity & Shortcuts → Request URL:** `slack_interactivity_url`
- **App Home:** enable the Home tab.

Then install the app to a workspace from your homepage and smoke-test hide/discover.

### Redeploying code changes

```bash
./deploy.sh          # build + tofu apply (with confirmation) + CloudFront invalidation
./deploy.sh -y       # non-interactive (auto-approve)
./deploy.sh --skip-build --no-wait
```

## Secrets & safety 🔐

Five secrets are needed: the Slack signing secret, OAuth client secret, bot token, the
Fernet `token_enc_key` that encrypts each team's stored Slack token, and an OAuth `state`
value. They live **only** in SSM Parameter Store (SecureString), read by the Lambda at
runtime (`src/config.py`).

Terraform provisions each parameter with the literal value `PLACEHOLDER` and never manages
it thereafter (`ignore_changes` on value); real values are pushed exclusively through the
gitignored `infra/set-secrets.sh`. No secret is ever in Terraform config/state, tfvars, or
any tracked file. `.gitignore` also excludes `*.tfvars`, `.terraform/`, and build artifacts.

## Cost & abuse controls

- **Static site served entirely by CloudFront + S3** (no Lambda) — the Lambda is reachable
  only via the `api.` domain.
- **Default `execute-api` endpoint disabled** — the raw `execute-api` URL 403s; only the
  custom domain reaches the Lambda.
- **Stage throttling** (`api_throttle_rate_limit` / `..._burst_limit`) 429s excess before
  invoking the Lambda.
- **Reserved concurrency** (`lambda_reserved_concurrency`) caps simultaneous executions.
- **Batched secret load** — one `get_parameters_by_path` per cold start, cached per
  container (warm invocations hit SSM zero times).

All are tunable in `infra/variables.tf`.

---

Built with OpenTofu. Contributions welcome.
