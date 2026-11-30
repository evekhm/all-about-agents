variable "region" {
  description = "Primary Google Cloud region."
  type        = string
  default     = "us-central1"
}

variable "lab_users" {
  description = "IAM members allowed through IAP to the governed agent web UI (e.g. [\"user:you@example.com\"])."
  type        = list(string)
}
