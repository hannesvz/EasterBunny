# EasterBunny — OpenTofu (infra/)

Defines the entire EasterBunny stack in AWS (`us-east-1` by default).
Use **`tofu`**, never `terraform` — the syntax is identical.

## What this manages

| File | Resources |
|------|-----------|
| `dynamodb.tf` | `easterbunny_teams` (+ `enabled-index`), `easterbunny_eggs` (+ `found_by-index`) |
| `iam.tf` | `easterbunny-role` + policies `easterbunny-ddb`, `easterbunny-lambda`, `easterbunny-logs`, `easterbunny-ssm-read` |
| `ssm.tf` | 5 SecureString params under `/easterbunny/*` (PLACEHOLDER, `ignore_changes`) |
| `lambda.tf` | `easterbunny` function (python3.13), built from `../src` + `requirements.txt` |
| `logs.tf` | `/aws/lambda/easterbunny` log group |
| `apigateway.tf` | REST API `easterbunny`, Slack routes, prod stage, invoke permission, **default endpoint disabled + stage throttling** |
| `acm.tf` | Wildcard cert for the root domain + `*.<root domain>`, DNS-validated |
| `static_site.tf` | Private S3 bucket (OAC) + CloudFront + uploaded `../static` content |
| `domain.tf` | `api.` custom domain + Route53 aliases (apex & `static.` → CloudFront, `api.` → API GW) |
| `eventbridge.tf` | `schedule_easter_eggs_{hour,day,week}` seeding rules/targets/permissions |
| `scheduler.tf` | EventBridge Scheduler group `easterbunny` + `easterbunny-scheduler` invoke role + `easterbunny-scheduler-manage` policy (one-off per-egg schedules) |

**Referenced, not managed**: the Route53 hosted zone (`data.tf`) — created outside this
stack; this config only looks it up by name and adds records to it. Configure the domains
and zone name in `variables.tf` (or a `terraform.tfvars`).

Static site content lives in `../static/` (`index.html`, `installed.html`, `img/*`),
uploaded to S3 by `static_site.tf`. Edit those files and `tofu apply` to publish (a
CloudFront invalidation may be needed to see changes immediately — `deploy.sh` does this
for you).

### Abuse / cost controls

The static site is served entirely by CloudFront + S3 (no Lambda). The Lambda is reachable
only through the `api.` domain, with these guards (tunable via variables):

- **Default `execute-api` endpoint disabled** — the raw `https://<id>.execute-api.../prod`
  URL returns 403; only the custom domain reaches the Lambda.
- **Stage throttling** — `api_throttle_rate_limit` (20 rps) / `api_throttle_burst_limit`
  (40); excess is `429`'d at API Gateway before invoking the Lambda.
- **Reserved concurrency** — `lambda_reserved_concurrency` (10) caps simultaneous
  executions.
- **Batched secret load** — `src/config.py` pulls all secrets in one
  `get_parameters_by_path` call per cold start, cached per container (warm = zero SSM).

## First-time deploy

```bash
# 0. Build the Lambda package (pip deps + app source)
./build.sh

# 1. Create the remote-state backend (once)
cd bootstrap && tofu init && tofu apply && cd ..

# 2. Init against the S3 backend and apply. This creates the SSM secret parameters
#    with PLACEHOLDER values — the Lambda comes up but Slack calls won't work yet.
tofu init
tofu apply

# 3. Set the real secret values in SSM. The Lambda reads them at runtime, so they go
#    live on the next cold start — no second apply needed.
cp set-secrets.sh.example set-secrets.sh   # then edit in the real values
./set-secrets.sh
```

> Requires network access to build the package (`build.sh` uses `pip`) — run it wherever
> you have internet, then `tofu apply`.
>
> The state backend (`versions.tf`) and bootstrap (`bootstrap/main.tf`) hardcode the AWS
> CLI profile as `default` (backend blocks can't use variables). Edit those two files if
> your profile is named differently. Everything else takes the profile from
> `var.aws_profile`.

### Secrets

Secrets are **never** stored in Terraform config, state, tfvars, or any tracked file.
They live only in SSM Parameter Store (`/easterbunny/*`, SecureString):

- **Terraform** creates each parameter with the literal value `PLACEHOLDER` and
  `ignore_changes = [value]` — so a fresh deploy shows `PLACEHOLDER` in the console and
  Terraform never reads or stores a real value.
- **`set-secrets.sh`** (gitignored; copy it from `set-secrets.sh.example`) holds the real
  values and pushes them to SSM with `put-parameter`. Edit a value and re-run it to rotate.
- **The Lambda** reads the parameters from SSM at runtime (`src/config.py`, cached per
  container), so updates take effect on the next cold start with no redeploy. The role
  gets `ssm:GetParameter` + `kms:Decrypt` (see `iam.tf`).

## After deploy

Update the Slack app config to point at the URLs — `tofu output` prints them:
`slack_oauth_redirect_url`, `slack_events_url`, `slack_interactivity_url`.

## Redeploying code

Use the convenience script in the repo root:

```bash
./deploy.sh          # build package + tofu apply (with confirmation) + CloudFront invalidation
./deploy.sh -y       # non-interactive (auto-approve)
./deploy.sh --skip-build --no-wait
```

Or do it by hand: re-run `./build.sh`, `tofu apply`, then
`aws cloudfront create-invalidation --distribution-id <id> --paths '/*'`.
