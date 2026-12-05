# Step 9 · Cloud SQL Data Access audit logs + 400-day BigQuery audit sinks (closes T8).

resource "google_project_iam_audit_config" "cloudsql_data_access" {
  project = local.data_project
  service = "cloudsql.googleapis.com"

  audit_log_config {
    log_type = "ADMIN_READ"
  }
  audit_log_config {
    log_type = "DATA_READ"
  }
  audit_log_config {
    log_type = "DATA_WRITE"
  }
}

resource "google_logging_project_sink" "data_access_to_bq" {
  project                = local.data_project
  name                   = "ep01-cloudsql-data-access-to-bq"
  destination            = "bigquery.googleapis.com/projects/${local.gov_project}/datasets/security_telemetry"
  filter                 = "logName:\"cloudaudit.googleapis.com%2Fdata_access\" AND resource.type=\"cloudsql_database\""
  unique_writer_identity = true

  bigquery_options {
    use_partitioned_tables = true
  }
}

resource "google_logging_project_sink" "agent_audit_to_bq" {
  project                = local.agent_project
  name                   = "ep01-agent-audit-to-bq"
  destination            = "bigquery.googleapis.com/projects/${local.gov_project}/datasets/security_telemetry"
  filter                 = "resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"governed-app\" AND (textPayload:\"governed_chat\" OR textPayload:\"HITL_\" OR textPayload:\"MODEL_ARMOR_BLOCK\" OR textPayload:\"QUARANTINE_\")"
  unique_writer_identity = true

  bigquery_options {
    use_partitioned_tables = true
  }
}

resource "google_bigquery_dataset_iam_member" "data_sink_writer" {
  project    = local.gov_project
  dataset_id = "security_telemetry"
  role       = "roles/bigquery.dataEditor"
  member     = google_logging_project_sink.data_access_to_bq.writer_identity
}

resource "google_bigquery_dataset_iam_member" "agent_sink_writer" {
  project    = local.gov_project
  dataset_id = "security_telemetry"
  role       = "roles/bigquery.dataEditor"
  member     = google_logging_project_sink.agent_audit_to_bq.writer_identity
}

# Allow governed-app's ADK BigQueryAgentAnalyticsPlugin to stream structured agent_events
# (including W3C trace_id) directly into gov-hub.security_telemetry.agent_events for
# db/bigquery/03_chain_of_custody.sql joins (T8).
resource "google_bigquery_dataset_iam_member" "agent_analytics_writer" {
  project    = local.gov_project
  dataset_id = "security_telemetry"
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${local.orders_agent_sa}"
}
