output "homepage_url" {
  description = "Public static homepage."
  value       = "https://${var.root_domain}"
}

output "static_assets_url" {
  description = "Static asset host (same CloudFront distribution)."
  value       = "https://${var.static_domain}"
}

output "cloudfront_domain" {
  description = "CloudFront distribution domain name."
  value       = aws_cloudfront_distribution.static.domain_name
}

output "cloudfront_distribution_id" {
  description = "CloudFront distribution ID (used for cache invalidation)."
  value       = aws_cloudfront_distribution.static.id
}

output "static_bucket" {
  value = aws_s3_bucket.static.id
}

output "lambda_function_name" {
  value = aws_lambda_function.easterbunny.function_name
}

output "dynamodb_tables" {
  value = [
    aws_dynamodb_table.teams.name,
    aws_dynamodb_table.eggs.name,
  ]
}

# --- Slack app configuration (set these in api.slack.com > your app) ---

output "slack_oauth_redirect_url" {
  description = "OAuth & Permissions > Redirect URLs."
  value       = "https://${var.api_domain}/slackauth"
}

output "slack_events_url" {
  description = "Event Subscriptions > Request URL."
  value       = "https://${var.api_domain}/slackevents"
}

output "slack_interactivity_url" {
  description = "Interactivity & Shortcuts > Request URL."
  value       = "https://${var.api_domain}/slackinteractivity"
}
