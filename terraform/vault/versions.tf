terraform {
  required_version = ">= 1.9"
  required_providers {
    vault = { source = "hashicorp/vault", version = "~> 5.14" }
  }
}

# VAULT_ADDR i VAULT_TOKEN ze środowiska (port-forward jak w Fazie 3, token admina).
provider "vault" {}
