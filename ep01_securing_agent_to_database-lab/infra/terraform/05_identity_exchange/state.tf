data "terraform_remote_state" "projects" {
  backend = "local"
  config = {
    path = "${path.module}/../00_projects/terraform.tfstate"
  }
}

data "terraform_remote_state" "tool_server" {
  backend = "local"
  config = {
    path = "${path.module}/../03_tool_server/terraform.tfstate"
  }
}

locals {
  project_ids      = data.terraform_remote_state.projects.outputs.project_ids
  project_numbers  = data.terraform_remote_state.projects.outputs.project_numbers
  gov_project      = local.project_ids["gov_hub"]
  agent_project    = local.project_ids["agent_runtime"]
  data_project     = local.project_ids["data_mcp"]
  net_project      = local.project_ids["net_host"]
  orders_agent_sa  = data.terraform_remote_state.tool_server.outputs.orders_agent_sa
  toolbox_read_sa  = data.terraform_remote_state.tool_server.outputs.toolbox_read_sa
  toolbox_write_sa = data.terraform_remote_state.tool_server.outputs.toolbox_write_sa
}
