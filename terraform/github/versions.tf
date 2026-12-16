terraform {
  required_version = ">= 1.9"
  required_providers {
    github = { source = "integrations/github", version = "~> 6.13" }
  }
}

# Token z GITHUB_TOKEN (export GITHUB_TOKEN=$(gh auth token)).
provider "github" {
  owner = var.github_owner
}
