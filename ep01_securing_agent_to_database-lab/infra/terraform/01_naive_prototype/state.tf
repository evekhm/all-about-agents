# Project IDs come from step 0 (infra/terraform/00_projects), applied first.
data "terraform_remote_state" "projects" {
  backend = "local"
  config = {
    path = "${path.module}/../00_projects/terraform.tfstate"
  }
}

locals {
  project_id     = data.terraform_remote_state.projects.outputs.project_ids["naive"]
  project_number = data.terraform_remote_state.projects.outputs.project_numbers["naive"]
}
