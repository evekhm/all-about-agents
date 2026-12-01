output "gov_project_id" {
  value = local.gov_project
}

output "gov_image_repo" {
  value = "${var.region}-docker.pkg.dev/${local.gov_project}/${google_artifact_registry_repository.gov_hub.repository_id}"
}

output "keycloak_sa" {
  value = google_service_account.keycloak.email
}

# Secret IDs only, never values. Read a value yourself with:
#   gcloud secrets versions access latest --secret=ep01-kc-alice --project=<project>
output "keycloak_secret_ids" {
  value = { for k, s in google_secret_manager_secret.kc_gov : k => s.secret_id }
}
