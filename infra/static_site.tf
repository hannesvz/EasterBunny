# Static site: private S3 bucket fronted by CloudFront (Origin Access Control).
# Serves the homepage (index.html), installed.html, and all images under /img/.

locals {
  static_root = "${path.module}/../static"

  # content types for the files we upload
  content_types = {
    html = "text/html; charset=utf-8"
    jpg  = "image/jpeg"
    png  = "image/png"
    css  = "text/css"
    js   = "application/javascript"
  }
}

resource "aws_s3_bucket" "static" {
  bucket = "easterbunny-static-${data.aws_caller_identity.current.account_id}"
}

resource "aws_s3_bucket_public_access_block" "static" {
  bucket                  = aws_s3_bucket.static.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# --- content upload -------------------------------------------------------------------

# top-level HTML pages
resource "aws_s3_object" "html" {
  for_each     = toset(["index.html", "installed.html"])
  bucket       = aws_s3_bucket.static.id
  key          = each.value
  source       = "${local.static_root}/${each.value}"
  etag         = filemd5("${local.static_root}/${each.value}")
  content_type = local.content_types["html"]
}

# images under /img/
resource "aws_s3_object" "img" {
  for_each     = fileset(local.static_root, "img/*")
  bucket       = aws_s3_bucket.static.id
  key          = each.value
  source       = "${local.static_root}/${each.value}"
  etag         = filemd5("${local.static_root}/${each.value}")
  content_type = local.content_types[reverse(split(".", each.value))[0]]
}

# --- CloudFront -----------------------------------------------------------------------

resource "aws_cloudfront_origin_access_control" "static" {
  name                              = "easterbunny-static-oac"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

resource "aws_cloudfront_distribution" "static" {
  enabled             = true
  is_ipv6_enabled     = true
  default_root_object = "index.html"
  comment             = "EasterBunny static site"
  price_class         = "PriceClass_100"
  aliases             = [var.root_domain, var.static_domain]

  origin {
    domain_name              = aws_s3_bucket.static.bucket_regional_domain_name
    origin_id                = "s3-static"
    origin_access_control_id = aws_cloudfront_origin_access_control.static.id
  }

  default_cache_behavior {
    target_origin_id       = "s3-static"
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD"]
    cached_methods         = ["GET", "HEAD"]
    # AWS managed "CachingOptimized" cache policy
    cache_policy_id = "658327ea-f89d-4fab-a63d-7e88639e58f6"
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    acm_certificate_arn      = aws_acm_certificate_validation.main.certificate_arn
    ssl_support_method       = "sni-only"
    minimum_protocol_version = "TLSv1.2_2021"
  }
}

# Bucket policy: allow only this CloudFront distribution (via OAC) to read objects.
resource "aws_s3_bucket_policy" "static" {
  bucket = aws_s3_bucket.static.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "AllowCloudFrontRead"
      Effect    = "Allow"
      Principal = { Service = "cloudfront.amazonaws.com" }
      Action    = "s3:GetObject"
      Resource  = "${aws_s3_bucket.static.arn}/*"
      Condition = {
        StringEquals = {
          "AWS:SourceArn" = aws_cloudfront_distribution.static.arn
        }
      }
    }]
  })
}
