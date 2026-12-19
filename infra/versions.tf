terraform {
  required_version = ">= 1.6"

  required_providers {
    github = {
      source  = "integrations/github"
      version = "~> 6.0"
    }
  }
}

# Auth: export GITHUB_TOKEN="$(gh auth token)" before running Terraform.
provider "github" {
  owner = var.owner
}
