# Step 2 · Governed foundation (`02_governed_foundation`)

Builds the governed network and data tier in the projects created by step 0:

- Shared VPC in `net_host` with no Cloud NAT and no default internet route
- PSC endpoint for Google APIs and Cloud Run (`10.255.0.10`, `vpc-sc` bundle) with private DNS for `*.googleapis.com` and `*.run.app` (door 2)
- Cloud SQL for PostgreSQL 15 with Private Service Connect only, reached at `10.10.2.50` (door 3); pgAudit and IAM database login on
- PSC network attachment subnet `/26` for the Agent Gateway (door 1, used in Track B)
- BigQuery datasets, including the 400-day `security_telemetry` dataset
- Workload service accounts for MCP Toolbox and the agent

Apply step 0 first: this module reads the project IDs from `../00_projects/terraform.tfstate`.

```bash
cp terraform.tfvars.example terraform.tfvars
terraform init
terraform apply
```

The full walkthrough is in [docs/LAB_GUIDE.md](../../../docs/LAB_GUIDE.md#step-2).
