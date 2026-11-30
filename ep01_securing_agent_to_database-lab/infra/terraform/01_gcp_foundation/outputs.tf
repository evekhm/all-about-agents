output "project_ids" {
  description = "Created five-project hierarchy IDs."
  value       = { for k, p in google_project.tier : k => p.project_id }
}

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

output "workforce_pool_name" {
  value = google_iam_workforce_pool.ep01_pool.name
}
