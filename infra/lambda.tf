# The Lambda deployment package is built by ./build.sh, which pip-installs the
# dependencies (slackclient, cryptography) for the Lambda platform into build/package
# and copies the app source in. Run ./build.sh before `tofu apply`.

data "archive_file" "package" {
  type        = "zip"
  source_dir  = "${path.module}/build/package"
  output_path = "${path.module}/build/easterbunny.zip"
}

resource "aws_lambda_function" "easterbunny" {
  function_name = var.function_name
  role          = aws_iam_role.easterbunny.arn
  runtime       = "python3.13"
  handler       = "lambda_function.lambda_handler"
  architectures = ["x86_64"]
  memory_size   = 256
  timeout       = 60

  reserved_concurrent_executions = var.lambda_reserved_concurrency

  filename         = data.archive_file.package.output_path
  source_code_hash = data.archive_file.package.output_base64sha256

  environment {
    variables = {
      # Non-secret config only. Secrets are read from SSM at runtime (src/config.py).
      emojis                 = var.emojis
      client_id              = var.slack_client_id
      static_base_url        = "https://${var.root_domain}"
      installed_redirect_url = "https://${var.root_domain}/installed.html"
      max_channels           = tostring(var.max_channels)
      max_admins             = tostring(var.max_admins)

      # EventBridge Scheduler one-off schedules created per auto-egg (see scheduler.tf).
      scheduler_group    = aws_scheduler_schedule_group.eggs.name
      scheduler_role_arn = aws_iam_role.scheduler.arn
      function_arn       = "arn:aws:lambda:${var.aws_region}:${data.aws_caller_identity.current.account_id}:function:${var.function_name}"
    }
  }

  depends_on = [
    aws_iam_role_policy_attachment.ddb,
    aws_iam_role_policy_attachment.invoke_self,
    aws_iam_role_policy_attachment.logs,
    aws_iam_role_policy_attachment.ssm_read,
    aws_iam_role_policy_attachment.scheduler_manage,
    aws_cloudwatch_log_group.easterbunny,
  ]
}
