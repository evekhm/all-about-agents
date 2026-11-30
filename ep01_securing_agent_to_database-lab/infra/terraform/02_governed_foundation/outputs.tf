output "shared_vpc_id" {
  value = google_compute_network.shared_vpc.id
}

output "psc_network_attachment_id" {
  value = google_compute_network_attachment.psc_agw.id
}

output "cloudsql_psc_endpoint_ip" {
  description = "Private IP of the Cloud SQL PSC endpoint (door 3)."
  value       = google_compute_address.orders_pg_psc.address
}

output "cloudsql_dns_name" {
  description = "Instance DNS name used by the Cloud SQL Auth Proxy in --psc mode."
  value       = google_sql_database_instance.orders_pg.dns_name
}

output "cloudsql_connection_name" {
  value = google_sql_database_instance.orders_pg.connection_name
}

output "data_mcp_project_id" {
  value = local.project_ids["data_mcp"]
}

output "net_host_project_id" {
  value = local.project_ids["net_host"]
}

output "services_subnet_self_link" {
  value = google_compute_subnetwork.services.self_link
}

output "data_mcp_image_repo" {
  value = "${var.region}-docker.pkg.dev/${local.project_ids["data_mcp"]}/${google_artifact_registry_repository.data_mcp.repository_id}"
}

output "db_setup_sa" {
  value = google_service_account.db_setup.email
}

output "pg_admin_password_secret" {
  value = google_secret_manager_secret.pg_admin_password.secret_id
}

output "toolbox_read_iam_user" {
  value = google_sql_user.toolbox_iam["read"].name
}

output "toolbox_write_iam_user" {
  value = google_sql_user.toolbox_iam["write"].name
}
