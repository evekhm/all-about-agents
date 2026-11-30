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
