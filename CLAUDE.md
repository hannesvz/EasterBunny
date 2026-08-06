# CLAUDE.md — EasterBunny project

Operating instructions for Claude Code (or any dev) working in this repo. Read this first.

## What this project is

**EasterBunny** is a distributed (multi-workspace) Slack app that "hides Easter eggs"
in Slack channels by posting a message, cycling its emoji via message updates, then
turning it into a button. Users click the button to "discover" the egg. Eggs can be
hidden manually (admin UI) or on an automatic schedule.

The app runs **serverless on AWS** and is defined end-to-end with **OpenTofu**. See
`README.md` for the architecture and a step-by-step guide to deploying your own copy.

## Hard rules

- **Terraform is run with `tofu`, never `terraform`.** Syntax is identical
  (`tofu init`, `tofu plan`, `tofu apply`). Never invoke the `terraform` CLI.
- **Never commit secrets.** Real secrets (Slack signing secret, client secret, bot token,
  Fernet `token_enc_key`, OAuth state) live only in SSM Parameter Store and are read by the
  Lambda at runtime. They are pushed via the gitignored `infra/set-secrets.sh` and must
  never land in a tracked file, README, or CLAUDE.md. `.gitignore` already excludes
  `*.tfvars`, `secrets*`, `set-secrets.sh`, and `.terraform/`.
- **AWS profile / region are configurable.** The default profile is `default` and the
  default region is `us-east-1`. The profile is a variable (`var.aws_profile`) everywhere
  except the state backend (`infra/versions.tf`) and bootstrap (`infra/bootstrap/main.tf`),
  which hardcode it because Terraform backend blocks can't use variables.

## Conventions

- App source lives in `src/`. OpenTofu config lives in `infra/`.
- Static site content lives in `static/` (`index.html`, `installed.html`, `img/`), served
  from S3 + CloudFront — NOT from the Lambda.
- Keep `README.md` and `infra/README.md` up to date after any meaningful change.

## Useful facts

- Region defaults to `us-east-1` (`var.aws_region`).
- Lambda: `easterbunny` (python3.13, handler `lambda_function.lambda_handler`). Deps
  (`slack_sdk`, `cryptography`) are bundled by `infra/build.sh` — no Lambda layers.
- Domains (all under the Route53 zone named by `var.route53_zone_name`, which the stack
  looks up but does not create):
  - root domain + `static.` → CloudFront → S3 (static site + images).
  - `api.` → API Gateway (regional) → Lambda (Slack endpoints only).
- Automatic eggs use one self-deleting EventBridge Scheduler entry per egg (schedule group
  `easterbunny`); the three `schedule_easter_eggs_{hour,day,week}` EventBridge rules act as
  cron seeders. No polling loop, no schedules table.
- See `README.md` for the full architecture and data model, and `infra/README.md` for a
  per-file map of the OpenTofu config.
