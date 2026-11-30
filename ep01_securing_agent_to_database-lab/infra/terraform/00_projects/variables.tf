variable "folder_id" {
  description = "Numeric ID of the folder that holds the Episode 01 lab projects."
  type        = string
}

variable "billing_account" {
  description = "Billing account ID (XXXXXX-XXXXXX-XXXXXX) attached to all five projects."
  type        = string
}

variable "project_prefix" {
  description = "Prefix for project IDs; a random suffix keeps them globally unique."
  type        = string
  default     = "ep01"
}

variable "monthly_budget_usd" {
  description = "Monthly budget alert for the five lab projects, in USD. 0 skips the budget (it needs the Billing Account Costs Manager role)."
  type        = number
  default     = 0
}

variable "quota_project" {
  description = "Existing project ID billed for Terraform's own API calls (required when monthly_budget_usd > 0 so billingbudgets.googleapis.com has a quota project)."
  type        = string
  default     = ""
}
