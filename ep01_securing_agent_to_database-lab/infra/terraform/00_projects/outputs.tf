output "project_ids" {
  description = "Project IDs by role: net_host, gov_hub, agent_runtime, data_mcp, naive."
  value       = { for k, p in google_project.tier : k => p.project_id }
}

output "project_numbers" {
  description = "Project numbers by role (needed for VPC-SC and IAM bindings in later steps)."
  value       = { for k, p in google_project.tier : k => p.number }
}
