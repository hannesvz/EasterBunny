# REST API (regional) fronting the Lambda via AWS_PROXY. All methods are public
# (authorization NONE) — Slack request verification happens inside the Lambda.

resource "aws_api_gateway_rest_api" "easterbunny" {
  name = "easterbunny"

  # Only reachable via the api.easterbunny.co.za custom domain — the default
  # https://<id>.execute-api.../prod URL is disabled so it can't be hammered directly.
  disable_execute_api_endpoint = true

  endpoint_configuration {
    types = ["REGIONAL"]
  }
}

# Slack endpoints only. The homepage and /installed pages are served statically from
# S3 + CloudFront, so they are no longer routes on this API.
locals {
  routes = {
    slackevents        = { method = "POST" }
    slackinteractivity = { method = "POST" }
    slackauth          = { method = "GET" }
  }
}

resource "aws_api_gateway_resource" "route" {
  for_each    = local.routes
  rest_api_id = aws_api_gateway_rest_api.easterbunny.id
  parent_id   = aws_api_gateway_rest_api.easterbunny.root_resource_id
  path_part   = each.key
}

resource "aws_api_gateway_method" "route" {
  for_each      = local.routes
  rest_api_id   = aws_api_gateway_rest_api.easterbunny.id
  resource_id   = aws_api_gateway_resource.route[each.key].id
  http_method   = each.value.method
  authorization = "NONE"
}

resource "aws_api_gateway_integration" "route" {
  for_each                = local.routes
  rest_api_id             = aws_api_gateway_rest_api.easterbunny.id
  resource_id             = aws_api_gateway_resource.route[each.key].id
  http_method             = aws_api_gateway_method.route[each.key].http_method
  integration_http_method = "POST"
  type                    = "AWS_PROXY"
  uri                     = aws_lambda_function.easterbunny.invoke_arn
}

# Allow API Gateway to invoke the Lambda (covers every method/route on this API).
resource "aws_lambda_permission" "apigw" {
  statement_id  = "AllowAPIGatewayInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.easterbunny.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_api_gateway_rest_api.easterbunny.execution_arn}/*/*"
}

resource "aws_api_gateway_deployment" "easterbunny" {
  rest_api_id = aws_api_gateway_rest_api.easterbunny.id

  triggers = {
    redeploy = sha1(jsonencode([
      aws_api_gateway_resource.route,
      aws_api_gateway_method.route,
      aws_api_gateway_integration.route,
      aws_api_gateway_rest_api.easterbunny.disable_execute_api_endpoint,
    ]))
  }

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_api_gateway_stage" "prod" {
  rest_api_id   = aws_api_gateway_rest_api.easterbunny.id
  deployment_id = aws_api_gateway_deployment.easterbunny.id
  stage_name    = "prod"
}

# Default throttling for all methods on the stage — floods get 429'd at API Gateway
# before the Lambda is invoked.
resource "aws_api_gateway_method_settings" "throttle" {
  rest_api_id = aws_api_gateway_rest_api.easterbunny.id
  stage_name  = aws_api_gateway_stage.prod.stage_name
  method_path = "*/*"

  settings {
    throttling_rate_limit  = var.api_throttle_rate_limit
    throttling_burst_limit = var.api_throttle_burst_limit
  }
}
