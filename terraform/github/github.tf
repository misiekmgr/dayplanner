data "github_user" "owner" {
  username = var.github_owner
}

resource "github_repository" "dayplanner" {
  name       = var.repository
  visibility = "public"

  has_issues      = true
  has_projects    = true
  has_wiki        = true
  has_discussions = false

  allow_merge_commit          = true
  allow_rebase_merge          = true
  allow_squash_merge          = true
  allow_auto_merge            = false
  delete_branch_on_merge      = false
  squash_merge_commit_title   = "COMMIT_OR_PR_TITLE"
  squash_merge_commit_message = "COMMIT_MESSAGES"

  security_and_analysis {
    secret_scanning {
      status = "enabled"
    }
    secret_scanning_push_protection {
      status = "enabled"
    }
  }

  # Repozytorium z historią: Terraform nie może go usunąć (np. po zmianie nazwy zasobu).
  lifecycle {
    prevent_destroy = true
  }
}

# Ruleset z Fazy 2: PR + zielone test/build, liniowa historia, bez force-push.
# Flux (image automation) pcha commity "update images" kluczem deploy, stąd bypass DeployKey.
resource "github_repository_ruleset" "main" {
  name        = "main"
  repository  = github_repository.dayplanner.name
  target      = "branch"
  enforcement = "active"

  conditions {
    ref_name {
      include = ["~DEFAULT_BRANCH"]
      exclude = []
    }
  }

  bypass_actors {
    actor_type  = "DeployKey"
    bypass_mode = "always"
  }

  rules {
    deletion                = true
    non_fast_forward        = true
    required_linear_history = true

    pull_request {
      required_approving_review_count   = 0
      dismiss_stale_reviews_on_push     = false
      require_code_owner_review         = false
      require_last_push_approval        = false
      required_review_thread_resolution = false
      allowed_merge_methods             = ["merge", "squash", "rebase"]
    }

    required_status_checks {
      strict_required_status_checks_policy = false
      required_check {
        context = "test"
      }
      required_check {
        context = "build"
      }
    }
  }
}

# Faza 4: wdrożenie prod tylko z tagów v*, po akceptacji właściciela.
resource "github_repository_environment" "prod" {
  repository  = github_repository.dayplanner.name
  environment = "prod"

  reviewers {
    users = [data.github_user.owner.id]
  }

  deployment_branch_policy {
    protected_branches     = false
    custom_branch_policies = true
  }
}

resource "github_repository_environment_deployment_policy" "prod_tags" {
  repository  = github_repository.dayplanner.name
  environment = github_repository_environment.prod.environment
  tag_pattern = "v*"
}
