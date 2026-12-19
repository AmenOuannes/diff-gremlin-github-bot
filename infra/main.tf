# Home repository: adopt the existing repo instead of creating a new one.
import {
  to = github_repository.home
  id = var.home_repository
}

resource "github_repository" "home" {
  name         = var.home_repository
  description  = "AI gremlin that hunts bugs in your PRs."
  visibility   = var.visibility
  has_issues   = true
  has_projects = false
  has_wiki     = false

  lifecycle {
    prevent_destroy = true
  }
}

# Per-project reviewer allowlist, read by the workflow as vars.DIFF_GREMLIN_ALLOWED_USERS.
# The AI key is NOT managed here. Add one with:
#   gh secret set ANTHROPIC_API_KEY --repo OWNER/REPO   (or OPENAI_API_KEY)
resource "github_actions_variable" "allowed_users" {
  for_each = var.projects

  repository    = each.key
  variable_name = "DIFF_GREMLIN_ALLOWED_USERS"
  value         = join(",", each.value)
}
