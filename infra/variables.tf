variable "owner" {
  description = "GitHub user or organization that owns the repositories."
  type        = string
}

variable "home_repository" {
  description = "Repository that hosts the Diff Gremlin Action."
  type        = string
  default     = "diff-gremlin-github-bot"
}

variable "visibility" {
  description = "Visibility of the home repository. Public so other repositories can use the Action."
  type        = string
  default     = "public"

  validation {
    condition     = contains(["private", "public"], var.visibility)
    error_message = "visibility must be \"private\" or \"public\"."
  }
}

variable "projects" {
  description = "Repositories that use Diff Gremlin. Map of repository name to allowed reviewer logins."
  type        = map(list(string))

  validation {
    condition     = alltrue([for users in values(var.projects) : length(users) > 0])
    error_message = "Each project needs at least one allowed reviewer."
  }
}
