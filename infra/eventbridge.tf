# EventBridge (default bus) rules that seed automatic eggs.
#
#   schedule_easter_eggs_hour  : seeds hourly auto-eggs
#   schedule_easter_eggs_day   : seeds daily  auto-eggs
#   schedule_easter_eggs_week  : seeds weekly auto-eggs
#
# Each rule fires the Lambda with {"cron": "<period>"}; schedule_eggs() then creates one
# self-deleting EventBridge Scheduler entry per egg (see scheduler.tf). The old per-minute
# auto_bunny drain rule + easterbunny_schedules polling table were retired in Phase 3.

locals {
  schedules = {
    schedule_easter_eggs_hour = {
      schedule_expression = "cron(0 * * * ? *)"
      input               = jsonencode({ cron = "hour" })
    }
    schedule_easter_eggs_day = {
      schedule_expression = "cron(0 0 ? * * *)"
      input               = jsonencode({ cron = "day" })
    }
    schedule_easter_eggs_week = {
      schedule_expression = "cron(0 0 ? * 2 *)"
      input               = jsonencode({ cron = "week" })
    }
  }
}

resource "aws_cloudwatch_event_rule" "schedule" {
  for_each            = local.schedules
  name                = each.key
  schedule_expression = each.value.schedule_expression
}

resource "aws_cloudwatch_event_target" "schedule" {
  for_each  = local.schedules
  rule      = aws_cloudwatch_event_rule.schedule[each.key].name
  target_id = each.key
  arn       = aws_lambda_function.easterbunny.arn
  input     = each.value.input
}

resource "aws_lambda_permission" "events" {
  for_each      = local.schedules
  statement_id  = "AllowEvents-${each.key}"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.easterbunny.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.schedule[each.key].arn
}
