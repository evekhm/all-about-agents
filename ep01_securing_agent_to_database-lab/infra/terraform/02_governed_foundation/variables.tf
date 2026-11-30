variable "org_id" {
  description = "Google Cloud organization ID (numeric); used for the workforce pool."
  type        = string
}

variable "region" {
  description = "Primary Google Cloud region."
  type        = string
  default     = "us-central1"
}

variable "enable_workforce_federation" {
  description = "Create the Keycloak workforce pool (later step, after Keycloak is deployed)."
  type        = bool
  default     = false
}

variable "corp_idp_issuer_uri" {
  description = "Keycloak OIDC issuer URI for Workforce Identity Federation."
  type        = string
  default     = "https://keycloak.example.invalid/realms/ep01"
}

variable "corp_idp_client_id" {
  description = "OIDC client ID registered in Keycloak for Workforce Identity Federation."
  type        = string
  default     = "ep01-workforce-client"
}
