data "terraform_remote_state" "projects" {
  backend = "local"
  config = {
    path = "${path.module}/../00_projects/terraform.tfstate"
  }
}

locals {
  project_ids     = data.terraform_remote_state.projects.outputs.project_ids
  project_numbers = data.terraform_remote_state.projects.outputs.project_numbers
  gov_project     = local.project_ids["gov_hub"]
  agent_project   = local.project_ids["agent_runtime"]
  data_project    = local.project_ids["data_mcp"]
}
