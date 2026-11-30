variable "region" {
  description = "Region for the prototype's network, database and Cloud Run services."
  type        = string
  default     = "us-central1"
}

variable "lab_users" {
  description = "Members allowed through IAP to the prototype's web services, e.g. [\"user:you@example.com\", \"group:lab@example.com\"]."
  type        = list(string)
}
