output "gov_project_id" {
  value = local.gov_project
}

output "data_project_id" {
  value = local.data_project
}

output "agent_project_id" {
  value = local.agent_project
}

output "data_access_sink_writer" {
  value = google_logging_project_sink.data_access_to_bq.writer_identity
}

output "agent_audit_sink_writer" {
  value = google_logging_project_sink.agent_audit_to_bq.writer_identity
}
