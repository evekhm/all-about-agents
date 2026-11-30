---
time: 30 min
diagram: 2
lab_status: partly ready
flips: network half of T6
---

# Step 2: Build the governed network

![Step 2 adds the governed network and the data tier: private endpoints for Google APIs and for Cloud SQL, and no way out to the internet.](img/step-2.png)

Now the governed side begins, from the bottom up. You build a network with **no way out to the internet**: no Cloud NAT, and not even a default route. Google services are reached through one private address (`10.255.0.10`), and the database through another (`10.10.2.50`). Your laptop can't reach this database at all, and that's the point.

```bash
set -a && source .env && set +a
cd infra/terraform/02_governed_foundation
cat > terraform.tfvars <<EOT
org_id = "$ORG_ID"
region = "$REGION"
EOT
terraform init && terraform apply
terraform output
cd ../../..
```

## You should see

`cloudsql_psc_endpoint_ip = "10.10.2.50"`. In the console the instance has no public IP and no private-services peering.

!!! note "Still to build in this step"

    Loading the schema needs something inside the network, a small Cloud Run job that connects through the private endpoint. It comes with a check that nothing inside can reach the internet. Your coding agent builds and runs it (runbook, step 2), and this page gets the commands once it's tested.
