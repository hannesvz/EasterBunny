# EventBridge Scheduler: one-off, self-deleting schedules — one per automatic egg.
# Replaces the retired auto_bunny per-minute polling loop + easterbunny_schedules table.
#
# schedule_eggs() (src/easter_eggs.py) calls scheduler:CreateSchedule once per egg into
# the group below, each an at(...) one-timer that invokes the Lambda with
# {ad_hoc, team_id} and then deletes itself (ActionAfterCompletion=DELETE).

# Namespaces all per-egg schedules; keeps them off the default group.
resource "aws_scheduler_schedule_group" "eggs" {
  name = "easterbunny"
}

# Role that EventBridge Scheduler assumes to invoke the Lambda.
resource "aws_iam_role" "scheduler" {
  name = "easterbunny-scheduler"
  path = "/service-role/"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "scheduler.amazonaws.com" }
      Action    = "sts:AssumeRole"
      Condition = {
        StringEquals = {
          "aws:SourceAccount" = data.aws_caller_identity.current.account_id
        }
      }
    }]
  })
}

resource "aws_iam_role_policy" "scheduler_invoke" {
  name = "invoke-easterbunny"
  role = aws_iam_role.scheduler.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "lambda:InvokeFunction"
      Resource = "arn:aws:lambda:${var.aws_region}:${data.aws_caller_identity.current.account_id}:function:${var.function_name}"
    }]
  })
}

# Lets the Lambda create/delete per-egg schedules in the group and pass the invoke role.
resource "aws_iam_policy" "scheduler_manage" {
  name = "easterbunny-scheduler-manage"
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "ManageSchedules"
        Effect = "Allow"
        Action = [
          "scheduler:CreateSchedule",
          "scheduler:DeleteSchedule",
        ]
        Resource = "arn:aws:scheduler:${var.aws_region}:${data.aws_caller_identity.current.account_id}:schedule/${aws_scheduler_schedule_group.eggs.name}/*"
      },
      {
        Sid      = "PassSchedulerRole"
        Effect   = "Allow"
        Action   = "iam:PassRole"
        Resource = aws_iam_role.scheduler.arn
        Condition = {
          StringEquals = {
            "iam:PassedToService" = "scheduler.amazonaws.com"
          }
        }
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "scheduler_manage" {
  role       = aws_iam_role.easterbunny.name
  policy_arn = aws_iam_policy.scheduler_manage.arn
}
