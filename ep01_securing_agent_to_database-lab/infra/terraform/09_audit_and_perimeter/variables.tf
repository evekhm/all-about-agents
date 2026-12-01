variable "region" {
  type    = string
  default = "us-central1"
}

variable "enable_vpc_sc_dry_run" {
  description = "Set true only when you have an org-level Access Context Manager policy ID and want to create a dry-run VPC-SC perimeter."
  type        = bool
  default     = false
}

variable "access_policy_id" {
  description = "Numeric Access Context Manager policy ID (required when enable_vpc_sc_dry_run = true)."
  type        = string
  default     = ""
}
