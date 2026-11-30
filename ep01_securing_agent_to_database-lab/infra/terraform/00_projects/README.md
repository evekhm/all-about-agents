# Step 0b · Projects (`00_projects`)

Creates the five lab projects in your folder, links billing, and enables the APIs each one needs. Projects are created once, up front; every later step adds resources to them.

| Key | Project | Used from |
| :--- | :--- | :--- |
| `naive` | Vulnerable prototype, outside the perimeter | Step 1 |
| `net_host` | Shared VPC host: subnets, PSC endpoints, private DNS | Step 2 |
| `data_mcp` | Cloud SQL, BigQuery, MCP Toolbox | Step 2 |
| `agent_runtime` | Governed agent (Cloud Run in Track A, Agent Runtime in Track B) | Step 3 |
| `gov_hub` | Gateways, Agent Registry, Model Armor, audit sink | Steps 6–9 |

```bash
cp terraform.tfvars.example terraform.tfvars   # git-ignored; put your real IDs here
terraform init
terraform apply
```

State is kept locally in this directory; later steps read the project IDs from it.
