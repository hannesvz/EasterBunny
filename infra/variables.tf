variable "aws_region" {
  description = "AWS region for all EasterBunny resources."
  type        = string
  default     = "us-east-1"
}

variable "aws_profile" {
  description = "Local AWS CLI profile to use."
  type        = string
  default     = "default"
}

variable "function_name" {
  description = "Lambda function name. Must stay 'easterbunny' — the app self-invokes by this name and code hardcodes it."
  type        = string
  default     = "easterbunny"
}

# --- Domains (all under the easterbunny.co.za hosted zone) ---

variable "root_domain" {
  description = "Apex domain, served by CloudFront (static site + assets)."
  type        = string
  default     = "easterbunny.co.za"
}

variable "static_domain" {
  description = "Additional alias for the static site / assets (same CloudFront distribution)."
  type        = string
  default     = "static.easterbunny.co.za"
}

variable "api_domain" {
  description = "Subdomain fronting the API Gateway (Slack endpoints)."
  type        = string
  default     = "api.easterbunny.co.za"
}

variable "route53_zone_name" {
  description = "Hosted zone that owns all the domains above."
  type        = string
  default     = "easterbunny.co.za"
}

# --- Public / non-secret app config ---

variable "emojis" {
  description = "Comma-separated emoji sequence used while hiding an egg (starter, mid, final)."
  type        = string
  default     = "rabbit2,leaves,egg"
}

variable "slack_client_id" {
  description = "Slack OAuth client_id (public — also embedded in the static homepage)."
  type        = string
  default     = "3868248284758.3877293907332"
}

# --- User-controlled list caps ---

variable "max_channels" {
  description = "Max channels a team can select for auto-eggs (bounds DDB size + per-channel query cost + Slack view size)."
  type        = number
  default     = 50
}

variable "max_admins" {
  description = "Max admins a team can select."
  type        = number
  default     = 30
}

# --- Abuse / cost controls ---

variable "lambda_reserved_concurrency" {
  description = "Max simultaneous Lambda executions. Caps blast radius/cost under a flood."
  type        = number
  default     = 10
}

variable "api_throttle_rate_limit" {
  description = "Steady-state requests/sec allowed at the API stage before 429."
  type        = number
  default     = 20
}

variable "api_throttle_burst_limit" {
  description = "Burst request allowance at the API stage before 429."
  type        = number
  default     = 40
}

# NOTE: Secrets are NOT Terraform variables. They live only in SSM Parameter Store,
# created here as PLACEHOLDER and set out-of-band by ./set-secrets.sh. See ssm.tf.
