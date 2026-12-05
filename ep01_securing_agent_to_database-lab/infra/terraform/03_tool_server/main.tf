# Step 3 · MCP Toolbox tool servers (data-mcp) and governed agent runtime foundation (agent-rt).

resource "google_project_service" "agent_rt_apis" {
  for_each           = toset(["iap.googleapis.com", "secretmanager.googleapis.com"])
  project            = local.agent_project
  service            = each.value
  disable_on_destroy = false
}

resource "google_artifact_registry_repository" "agent_rt" {
  project       = local.agent_project
  location      = var.region
  repository_id = "ep01"
  format        = "DOCKER"
}

resource "google_project_iam_member" "agent_rt_build_roles" {
  for_each = toset([
    "roles/artifactregistry.writer",
    "roles/logging.logWriter",
    "roles/storage.objectViewer",
  ])
  project = local.agent_project
  role    = each.value
  member  = "serviceAccount:${local.project_numbers["agent_runtime"]}-compute@developer.gserviceaccount.com"
}

# Direct VPC egress from Cloud Run in agent-rt into the Shared VPC services subnet (net-host).
resource "google_project_service_identity" "agent_rt_run_sa" {
  provider = google-beta
  project  = local.agent_project
  service  = "run.googleapis.com"
}

resource "google_compute_subnetwork_iam_member" "agent_rt_run_network_user" {
  project    = local.net_project
  region     = var.region
  subnetwork = "ep01-services-subnet"
  role       = "roles/compute.networkUser"
  member     = "serviceAccount:${google_project_service_identity.agent_rt_run_sa.email}"
}

resource "google_compute_subnetwork_iam_member" "agent_rt_cloudservices_network_user" {
  project    = local.net_project
  region     = var.region
  subnetwork = "ep01-services-subnet"
  role       = "roles/compute.networkUser"
  member     = "serviceAccount:${local.project_numbers["agent_runtime"]}@cloudservices.gserviceaccount.com"
}

resource "google_project_iam_member" "agent_rt_run_network_viewer" {
  project = local.net_project
  role    = "roles/compute.networkViewer"
  member  = "serviceAccount:${google_project_service_identity.agent_rt_run_sa.email}"
}

# Governed agent runtime permissions: call Gemini on Vertex AI, log, and invoke internal MCP Toolbox in data-mcp.
resource "google_project_iam_member" "orders_agent_roles" {
  for_each = toset([
    "roles/aiplatform.user",
    "roles/logging.logWriter",
  ])
  project = local.agent_project
  role    = each.value
  member  = "serviceAccount:${local.orders_agent_sa}"
}

resource "google_project_iam_member" "orders_agent_invokes_mcp" {
  project = local.data_project
  role    = "roles/run.invoker"
  member  = "serviceAccount:${local.orders_agent_sa}"
}

# Allow MCP Toolbox services to export OpenTelemetry spans (--telemetry-gcp) so incoming
# W3C traceparent headers propagate into Cloud SQL pgAudit sqlcommenter tags (T8).
resource "google_project_iam_member" "toolbox_cloudtrace_agent" {
  for_each = toset([local.toolbox_read_sa, local.toolbox_write_sa])
  project  = local.data_project
  role     = "roles/cloudtrace.agent"
  member   = "serviceAccount:${each.value}"
}

# IAP in front of governed-app in agent-rt.
resource "google_project_service_identity" "agent_rt_iap" {
  provider   = google-beta
  project    = local.agent_project
  service    = "iap.googleapis.com"
  depends_on = [google_project_service.agent_rt_apis]
}

resource "google_project_iam_member" "agent_rt_iap_invokes_run" {
  project = local.agent_project
  role    = "roles/run.invoker"
  member  = "serviceAccount:${google_project_service_identity.agent_rt_iap.email}"
}

resource "google_project_iam_member" "agent_rt_lab_users_iap" {
  for_each = toset(var.lab_users)
  project  = local.agent_project
  role     = "roles/iap.httpsResourceAccessor"
  member   = each.value
}

resource "google_project_iam_member" "orders_agent_passes_iap" {
  project = local.agent_project
  role    = "roles/iap.httpsResourceAccessor"
  member  = "serviceAccount:${local.orders_agent_sa}"
}

# Step 3 RS256 signing keypair for OBO JWT verification inside the VPC (replaced by Keycloak in Step 5).
# Private key stays in agent-rt; MCP Toolbox in data-mcp receives only the public key.
resource "tls_private_key" "step3_oidc" {
  algorithm = "RSA"
  rsa_bits  = 2048
}

resource "google_secret_manager_secret" "step3_oidc_privkey" {
  project   = local.agent_project
  secret_id = "ep01-step3-oidc-privkey"
  replication {
    auto {}
  }
  depends_on = [google_project_service.agent_rt_apis]
}

resource "google_secret_manager_secret_version" "step3_oidc_privkey" {
  secret      = google_secret_manager_secret.step3_oidc_privkey.id
  secret_data = tls_private_key.step3_oidc.private_key_pem
}

resource "google_secret_manager_secret_iam_member" "agent_reads_privkey" {
  project   = local.agent_project
  secret_id = google_secret_manager_secret.step3_oidc_privkey.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${local.orders_agent_sa}"
}

resource "google_secret_manager_secret" "step3_oidc_pubkey" {
  project   = local.data_project
  secret_id = "ep01-step3-oidc-pubkey"
  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_version" "step3_oidc_pubkey" {
  secret      = google_secret_manager_secret.step3_oidc_pubkey.id
  secret_data = tls_private_key.step3_oidc.public_key_pem
}

resource "google_secret_manager_secret_iam_member" "toolbox_reads_pubkey" {
  for_each  = toset([local.toolbox_read_sa, local.toolbox_write_sa])
  project   = local.data_project
  secret_id = google_secret_manager_secret.step3_oidc_pubkey.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${each.value}"
}
