resource "google_service_account" "toolbox_read" {
  project      = local.project_ids["data_mcp"]
  account_id   = "toolbox-read-sa"
  display_name = "MCP Toolbox Read-Only Service Account"
}

resource "google_service_account" "toolbox_write" {
  project      = local.project_ids["data_mcp"]
  account_id   = "toolbox-write-sa"
  display_name = "MCP Toolbox Write Service Account"
}

resource "google_service_account" "orders_agent" {
  project      = local.project_ids["agent_runtime"]
  account_id   = "orders-agent-sa"
  display_name = "Orders Agent Workload Service Account"
}

# Service identities required for Network Services and AgentRuntime.
# Track B also materializes gcp-sa-agentgateway and grants it roles/compute.networkViewer
# and roles/dns.reader before importing AgentConnectivityTemplate resources.
resource "google_project_service_identity" "networkservices_sa" {
  provider = google-beta
  project  = local.project_ids["gov_hub"]
  service  = "networkservices.googleapis.com"
}

resource "google_project_service_identity" "aiplatform_sa" {
  provider   = google-beta
  project    = local.project_ids["agent_runtime"]
  service    = "aiplatform.googleapis.com"
}

resource "google_project_iam_member" "aiplatform_gateway_viewer" {
  project = local.project_ids["gov_hub"]
  role    = "roles/networkservices.viewer"
  member  = "serviceAccount:${google_project_service_identity.aiplatform_sa.email}"
}

# IAM database login for MCP Toolbox (no passwords). In SQL, grant the lab roles
# toolbox_read_sa / toolbox_write_sa to these users (see docs/LAB_GUIDE.md, step 2).
resource "google_sql_user" "toolbox_iam" {
  for_each = {
    read  = google_service_account.toolbox_read.email
    write = google_service_account.toolbox_write.email
  }
  project  = local.project_ids["data_mcp"]
  instance = google_sql_database_instance.orders_pg.name
  name     = trimsuffix(each.value, ".gserviceaccount.com")
  type     = "CLOUD_IAM_SERVICE_ACCOUNT"
}

resource "google_project_iam_member" "toolbox_sql_roles" {
  for_each = {
    for pair in setproduct(["read", "write"], ["roles/cloudsql.client", "roles/cloudsql.instanceUser"]) :
    "${pair[0]}/${pair[1]}" => { sa = pair[0], role = pair[1] }
  }
  project = local.project_ids["data_mcp"]
  role    = each.value.role
  member  = "serviceAccount:${each.value.sa == "read" ? google_service_account.toolbox_read.email : google_service_account.toolbox_write.email}"
}

# Cloud Run job service account that initializes the PSC-only Cloud SQL schema from inside the Shared VPC.
resource "google_service_account" "db_setup" {
  project      = local.project_ids["data_mcp"]
  account_id   = "db-setup-sa"
  display_name = "Cloud SQL PSC schema setup job"
}

resource "google_project_iam_member" "db_setup_roles" {
  for_each = toset([
    "roles/cloudsql.client",
    "roles/logging.logWriter",
  ])
  project = local.project_ids["data_mcp"]
  role    = each.value
  member  = "serviceAccount:${google_service_account.db_setup.email}"
}

resource "google_secret_manager_secret_iam_member" "db_setup_pg_pw" {
  project   = local.project_ids["data_mcp"]
  secret_id = google_secret_manager_secret.pg_admin_password.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.db_setup.email}"
}

# Cloud Build default SA permissions in data-mcp (for db-setup and step 3 MCP Toolbox builds).
resource "google_project_iam_member" "data_mcp_build_roles" {
  for_each = toset([
    "roles/artifactregistry.writer",
    "roles/logging.logWriter",
    "roles/storage.objectViewer",
  ])
  project = local.project_ids["data_mcp"]
  role    = each.value
  member  = "serviceAccount:${local.project_numbers["data_mcp"]}-compute@developer.gserviceaccount.com"
}

# Direct VPC egress from Cloud Run in data-mcp into the Shared VPC services subnet (net-host).
resource "google_project_service_identity" "data_mcp_run_sa" {
  provider = google-beta
  project  = local.project_ids["data_mcp"]
  service  = "run.googleapis.com"
}

resource "google_compute_subnetwork_iam_member" "data_mcp_run_network_user" {
  project    = local.project_ids["net_host"]
  region     = var.region
  subnetwork = google_compute_subnetwork.services.name
  role       = "roles/compute.networkUser"
  member     = "serviceAccount:${google_project_service_identity.data_mcp_run_sa.email}"
}

resource "google_compute_subnetwork_iam_member" "data_mcp_cloudservices_network_user" {
  project    = local.project_ids["net_host"]
  region     = var.region
  subnetwork = google_compute_subnetwork.services.name
  role       = "roles/compute.networkUser"
  member     = "serviceAccount:${local.project_numbers["data_mcp"]}@cloudservices.gserviceaccount.com"
}

resource "google_project_iam_member" "data_mcp_run_network_viewer" {
  project = local.project_ids["net_host"]
  role    = "roles/compute.networkViewer"
  member  = "serviceAccount:${google_project_service_identity.data_mcp_run_sa.email}"
}
