---
time: 15 min
diagram: 0
lab_status: done
---

# Step 0: Create the five projects

![Step 0 adds the five empty projects: the frames in the picture.](img/step-0.png)

Terraform creates the five projects you'll fill one step at a time, links billing, and turns on their APIs.

```bash
set -a && source .env && set +a
# Required when MONTHLY_BUDGET_USD > 0 so the Billing Budgets API has an enabled quota project:
gcloud services enable billingbudgets.googleapis.com --project="$QUOTA_PROJECT"
cd infra/terraform/00_projects
cat > terraform.tfvars <<EOT
folder_id          = "$FOLDER_ID"
billing_account    = "$BILLING_ACCOUNT"
monthly_budget_usd = $MONTHLY_BUDGET_USD
quota_project      = "$QUOTA_PROJECT"
EOT
terraform init && terraform apply
terraform output project_ids
cd ../../..
```

Terraform shows a plan and asks for `yes` before it creates anything. Read the plan: it should only create projects, link billing and enable APIs.

## You should see

Five project IDs: `ep01-naive-…`, `ep01-net-host-…`, `ep01-data-mcp-…`, `ep01-agent-rt-…` and `ep01-gov-hub-…`. They also appear in the Cloud console under your folder.

!!! warning "If something goes wrong"

    - **Billing quota exceeded:** the billing account can't take five more projects; request more project quota.
    - **Permission denied on the folder:** you need Project Creator there.
    - **Budget errors:** set `MONTHLY_BUDGET_USD=0`, or get Billing Account Costs Manager.

## Optional: the Envoy lessons

From step 5 on, Envoy (a proxy) guards the agent. If it's new to you, the [three local Docker lessons](https://github.com/evekhm/all-about-agents/blob/main/ep01_securing_agent_to_database-lab/docs/envoy_lessons/README.md) take about 35 minutes: a basic proxy, a default-deny allowlist, and a callout that rewrites a header.
