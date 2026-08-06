terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.4"
    }
  }

  # Remote state — created by infra/bootstrap. Apply bootstrap first, then
  # `tofu init` here to migrate/attach to this backend.
  backend "s3" {
    bucket         = "easterbunny-terraform-state"
    key            = "easterbunny/terraform.tfstate"
    region         = "us-east-1"
    profile        = "default"
    dynamodb_table = "easterbunny-tf-lock"
    encrypt        = true
  }
}

provider "aws" {
  region  = var.aws_region
  profile = var.aws_profile

  default_tags {
    tags = {
      Project   = "easterbunny"
      ManagedBy = "OpenTofu"
    }
  }
}
