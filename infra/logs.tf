# Explicit log group so it is managed by Tofu (rather than auto-created by Lambda).
# Original had never-expire retention; keep that to match. Set a retention below if
# you'd rather cap it.

resource "aws_cloudwatch_log_group" "easterbunny" {
  name              = "/aws/lambda/${var.function_name}"
  retention_in_days = 0 # 0 = never expire (matches current)
}
