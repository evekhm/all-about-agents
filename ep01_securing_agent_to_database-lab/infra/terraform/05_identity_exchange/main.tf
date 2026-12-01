# Step 5 · Keycloak IdP in gov-hub + cross-project Cloud Run invoker IAM for token exchange.

resource "google_project_service" "gov_hub_apis" {
  for_each           = toset(["artifactregistry.googleapis.com", "cloudbuild.googleapis.com", "run.googleapis.com", "secretmanager.googleapis.com"])
  project            = local.gov_project
  service            = each.value
  disable_on_destroy = false
}

resource "random_password" "keycloak_admin" {
  length  = 24
  special = false
}

resource "google_secret_manager_secret" "keycloak_admin_password" {
  project    = local.gov_project
  secret_id  = "ep01-keycloak-admin-password"
  replication {
    auto {}
  }
  depends_on = [google_project_service.gov_hub_apis]
}

resource "google_secret_manager_secret_version" "keycloak_admin_password" {
  secret      = google_secret_manager_secret.keycloak_admin_password.id
  secret_data = random_password.keycloak_admin.result
}

resource "google_secret_manager_secret_iam_member" "keycloak_reads_admin_secret" {
  project   = local.gov_project
  secret_id = google_secret_manager_secret.keycloak_admin_password.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.keycloak.email}"
}

resource "google_artifact_registry_repository" "gov_hub" {
  project       = local.gov_project
  location      = var.region
  repository_id = "ep01"
  format        = "DOCKER"
  depends_on    = [google_project_service.gov_hub_apis]
}

resource "google_project_iam_member" "gov_hub_build_roles" {
  for_each = toset([
    "roles/artifactregistry.writer",
    "roles/logging.logWriter",
    "roles/storage.objectViewer",
  ])
  project = local.gov_project
  role    = each.value
  member  = "serviceAccount:${local.project_numbers["gov_hub"]}-compute@developer.gserviceaccount.com"
}

resource "google_service_account" "keycloak" {
  project      = local.gov_project
  account_id   = "keycloak-sa"
  display_name = "Keycloak OIDC / RFC 8693 IdP"
}

resource "google_project_iam_member" "keycloak_logs" {
  project = local.gov_project
  role    = "roles/logging.logWriter"
  member  = "serviceAccount:${google_service_account.keycloak.email}"
}

# Allow the agent runtime and MCP Toolbox services to call internal Keycloak over PSC + Cloud Run IAM.
resource "google_project_iam_member" "gov_hub_run_invokers" {
  for_each = toset([
    local.orders_agent_sa,
    local.toolbox_read_sa,
    local.toolbox_write_sa,
  ])
  project = local.gov_project
  role    = "roles/run.invoker"
  member  = "serviceAccount:${each.value}"
}

# Direct VPC egress from Cloud Run in gov-hub into the Shared VPC services subnet (net-host),
# so cross-project callers in the Shared VPC can reach internal Keycloak over PSC.
resource "google_project_service_identity" "gov_hub_run_sa" {
  provider   = google-beta
  project    = local.gov_project
  service    = "run.googleapis.com"
  depends_on = [google_project_service.gov_hub_apis]
}

resource "google_compute_subnetwork_iam_member" "gov_hub_run_network_user" {
  project    = local.net_project
  region     = var.region
  subnetwork = "ep01-services-subnet"
  role       = "roles/compute.networkUser"
  member     = "serviceAccount:${google_project_service_identity.gov_hub_run_sa.email}"
}

resource "google_compute_subnetwork_iam_member" "gov_hub_cloudservices_network_user" {
  project    = local.net_project
  region     = var.region
  subnetwork = "ep01-services-subnet"
  role       = "roles/compute.networkUser"
  member     = "serviceAccount:${local.project_numbers["gov_hub"]}@cloudservices.gserviceaccount.com"
}

resource "google_project_iam_member" "gov_hub_run_network_viewer" {
  project = local.net_project
  role    = "roles/compute.networkViewer"
  member  = "serviceAccount:${google_project_service_identity.gov_hub_run_sa.email}"
}
