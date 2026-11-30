output "project_id" {
  value = local.project_id
}

output "region" {
  value = var.region
}

output "db_private_ip" {
  description = "Private IP of the prototype's Cloud SQL instance (over VPC peering)."
  value       = google_sql_database_instance.naive.private_ip_address
}

output "db_admin_password" {
  description = "Shared admin password handed to the naive agent (synthetic lab data only)."
  value       = random_password.admin.result
  sensitive   = true
}

output "image_repo" {
  description = "Artifact Registry path for the lab images."
  value       = "${var.region}-docker.pkg.dev/${local.project_id}/${google_artifact_registry_repository.lab.repository_id}"
}

output "naive_agent_sa" {
  value = google_service_account.naive_agent.email
}

output "attacker_sink_sa" {
  value = google_service_account.attacker_sink.email
}

output "subnet" {
  value = google_compute_subnetwork.naive.name
}

output "network" {
  value = google_compute_network.naive.name
}
