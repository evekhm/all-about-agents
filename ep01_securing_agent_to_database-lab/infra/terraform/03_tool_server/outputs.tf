output "agent_project_id" {
  value = local.agent_project
}

output "data_project_id" {
  value = local.data_project
}

output "net_project_id" {
  value = local.net_project
}

output "agent_image_repo" {
  value = "${var.region}-docker.pkg.dev/${local.agent_project}/${google_artifact_registry_repository.agent_rt.repository_id}"
}

output "orders_agent_sa" {
  value = local.orders_agent_sa
}

output "toolbox_read_sa" {
  value = local.toolbox_read_sa
}

output "toolbox_write_sa" {
  value = local.toolbox_write_sa
}

output "step3_oidc_privkey_secret" {
  value = google_secret_manager_secret.step3_oidc_privkey.secret_id
}

output "step3_oidc_pubkey_secret" {
  value = google_secret_manager_secret.step3_oidc_pubkey.secret_id
}
