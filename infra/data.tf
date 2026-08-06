data "aws_caller_identity" "current" {}

# The easterbunny.co.za hosted zone (created outside this stack; we add records to it).
data "aws_route53_zone" "main" {
  name         = "${var.route53_zone_name}."
  private_zone = false
}
