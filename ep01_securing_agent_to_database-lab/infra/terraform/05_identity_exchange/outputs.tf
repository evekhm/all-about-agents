output "gov_project_id" {
  value = local.gov_project
}

output "gov_image_repo" {
  value = "${var.region}-docker.pkg.dev/${local.gov_project}/${google_artifact_registry_repository.gov_hub.repository_id}"
}

output "keycloak_sa" {
  value = google_service_account.keycloak.email
}
