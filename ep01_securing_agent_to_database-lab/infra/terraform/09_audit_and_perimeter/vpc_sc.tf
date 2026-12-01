# Optional org-level VPC Service Controls dry-run perimeter (set enable_vpc_sc_dry_run = true + access_policy_id).

resource "google_access_context_manager_service_perimeter" "ep01_dry_run" {
  count  = var.enable_vpc_sc_dry_run ? 1 : 0
  parent = "accessPolicies/${var.access_policy_id}"
  name   = "accessPolicies/${var.access_policy_id}/servicePerimeters/ep01_governed_perimeter"
  title  = "ep01_governed_perimeter"

  use_explicit_dry_run_spec = true

  spec {
    resources = [
      "projects/${local.project_numbers["agent_runtime"]}",
      "projects/${local.project_numbers["data_mcp"]}",
    ]
    restricted_services = [
      "sqladmin.googleapis.com",
      "bigquery.googleapis.com",
      "storage.googleapis.com",
      "secretmanager.googleapis.com",
      "aiplatform.googleapis.com",
      "modelarmor.googleapis.com",
    ]
  }
}
