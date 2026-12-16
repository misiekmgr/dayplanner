# Zasoby istniały przed Terraformem (Fazy 2 i 4), więc są importowane, a nie tworzone.
# Bloki zostają w repo: dla zasobów już w stanie są no-opem, a po utracie
# terraform.tfstate (stan jest lokalny) `terraform apply` odbuduje go z nich bez zmian w GitHubie.
import {
  to = github_repository.dayplanner
  id = "dayplanner"
}

import {
  to = github_repository_ruleset.main
  id = "dayplanner:29268573" # gh api repos/OWNER/dayplanner/rulesets --jq '.[].id'
}

import {
  to = github_repository_environment.prod
  id = "dayplanner:prod"
}

import {
  to = github_repository_environment_deployment_policy.prod_tags
  id = "dayplanner:prod:70961390" # .../environments/prod/deployment-branch-policies
}
