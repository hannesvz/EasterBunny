# Secret storage in SSM Parameter Store (SecureString).
#
# Terraform creates each parameter with the literal value "PLACEHOLDER" and then ignores
# the value forever (lifecycle.ignore_changes) — so a fresh apply shows "PLACEHOLDER" in
# the console for every secret, and Terraform never sees or stores a real value. The real
# values are pushed straight to SSM by the local ./set-secrets.sh script, and the Lambda
# reads them from SSM at runtime (see src/config.py), so no secret ever lives in Terraform
# state or config.

locals {
  secret_params = [
    "slack_signing_secret",
    "slack_bot_token",
    "client_secret",
    "token_enc_key",
    "slack_app_state",
  ]
}

resource "aws_ssm_parameter" "secret" {
  for_each = toset(local.secret_params)
  name     = "/easterbunny/${each.key}"
  type     = "SecureString"
  value    = "PLACEHOLDER" # real value set out-of-band via ./set-secrets.sh

  lifecycle {
    ignore_changes = [value]
  }
}
