output "agent_project_id" {
  value = local.agent_project
}

output "model_armor_template_name" {
  value = "projects/${local.agent_project}/locations/${var.region}/templates/${var.template_id}"
}

output "model_armor_psc_ca_secret" {
  value = google_secret_manager_secret.modelarmor_psc_ca.secret_id
}
