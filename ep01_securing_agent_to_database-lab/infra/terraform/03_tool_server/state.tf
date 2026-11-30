data "terraform_remote_state" "projects" {
  backend = "local"
  config = {
    path = "${path.module}/../00_projects/terraform.tfstate"
  }
}

data "terraform_remote_state" "foundation" {
  backend = "local"
  config = {
    path = "${path.module}/../02_governed_foundation/terraform.tfstate"
  }
}

locals {
  project_ids     = data.terraform_remote_state.projects.outputs.project_ids
  project_numbers = data.terraform_remote_state.projects.outputs.project_numbers
  agent_project   = local.project_ids["agent_runtime"]
  data_project    = local.project_ids["data_mcp"]
  net_project     = local.project_ids["net_host"]
  orders_agent_sa = "orders-agent-sa@${local.agent_project}.iam.gserviceaccount.com"
  toolbox_read_sa = "toolbox-read-sa@${local.data_project}.iam.gserviceaccount.com"
  toolbox_write_sa = "toolbox-write-sa@${local.data_project}.iam.gserviceaccount.com"
}
