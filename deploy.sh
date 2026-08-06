#!/usr/bin/env bash
#
# deploy.sh — build, deploy, and refresh EasterBunny.
#
# Steps:
#   1. Build the Lambda deployment package (pip deps + app source).
#   2. tofu init + apply in infra/ (creates/updates all AWS resources).
#   3. Invalidate the CloudFront cache so new static content is served immediately.
#
# This does NOT set secrets — those are managed separately via infra/set-secrets.sh.
# This also does NOT run infra/bootstrap (the remote-state backend); run that once first.
#
# Usage:
#   ./deploy.sh              # shows the plan and asks for confirmation before applying
#   ./deploy.sh -y           # auto-approve (non-interactive, e.g. CI)
#   ./deploy.sh --skip-build # reuse the existing build/ package
#   ./deploy.sh --no-wait    # don't wait for the CloudFront invalidation to complete
#
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
INFRA="$HERE/infra"

export AWS_PROFILE="${AWS_PROFILE:-default}"
export AWS_REGION="${AWS_REGION:-us-east-1}"

AUTO_APPROVE=""
SKIP_BUILD=""
WAIT_INVALIDATION="yes"
for arg in "$@"; do
  case "$arg" in
    -y|--yes)        AUTO_APPROVE="-auto-approve" ;;
    --skip-build)    SKIP_BUILD="yes" ;;
    --no-wait)       WAIT_INVALIDATION="" ;;
    -h|--help)       grep '^#' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

bold() { printf '\033[1m%s\033[0m\n' "$*"; }

bold "==> [1/3] Building Lambda package"
if [ -n "$SKIP_BUILD" ]; then
  echo "    skipped (--skip-build)"
else
  "$INFRA/build.sh"
fi

bold "==> [2/3] Deploying infrastructure (tofu)"
tofu -chdir="$INFRA" init -input=false >/dev/null
tofu -chdir="$INFRA" apply $AUTO_APPROVE

bold "==> [3/3] Invalidating CloudFront cache"
DIST_ID="$(tofu -chdir="$INFRA" output -raw cloudfront_distribution_id)"
INVALIDATION_ID="$(aws cloudfront create-invalidation \
  --distribution-id "$DIST_ID" \
  --paths '/*' \
  --query 'Invalidation.Id' --output text)"
echo "    distribution $DIST_ID — invalidation $INVALIDATION_ID created"

if [ -n "$WAIT_INVALIDATION" ]; then
  echo "    waiting for invalidation to complete..."
  aws cloudfront wait invalidation-completed \
    --distribution-id "$DIST_ID" --id "$INVALIDATION_ID"
  echo "    invalidation complete"
fi

bold "==> Done."
echo "Homepage:  $(tofu -chdir="$INFRA" output -raw homepage_url)"
echo "Slack URLs: run 'tofu -chdir=infra output' for the api.easterbunny.co.za endpoints."
