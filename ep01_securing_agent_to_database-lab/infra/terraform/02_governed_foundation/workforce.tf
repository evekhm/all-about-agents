# Turned on in a later step, once Keycloak is deployed (BigQuery path via Google Cloud STS).
# Workforce Identity Pool + OIDC Provider skeleton for Keycloak federation (BigQuery OBO path)
resource "google_iam_workforce_pool" "ep01_pool" {
  count             = var.enable_workforce_federation ? 1 : 0
  provider          = google-beta
  workforce_pool_id = "ep01-corp-pool"
  parent            = "organizations/${var.org_id}"
  location          = "global"
  display_name      = "Episode 01 Corporate Workforce Pool"
}

resource "google_iam_workforce_pool_provider" "keycloak_oidc" {
  count             = var.enable_workforce_federation ? 1 : 0
  provider          = google-beta
  workforce_pool_id = google_iam_workforce_pool.ep01_pool[0].workforce_pool_id
  location          = "global"
  provider_id       = "keycloak-oidc"
  display_name      = "Keycloak OIDC Provider"

  attribute_mapping = {
    "google.subject" = "assertion.sub"
    "google.groups"  = "assertion.groups"
  }

  oidc {
    issuer_uri = var.corp_idp_issuer_uri
    client_id  = var.corp_idp_client_id
  }
}
