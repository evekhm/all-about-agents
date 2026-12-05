---
time: 30 min
diagram: 2
lab_status: done
flips: network half of T6
---

# Step 2: Build the governed network

![Step 2 adds the governed network and the data tier: private endpoints for Google APIs and for Cloud SQL, and no way out to the internet.](img/step-2.png)


!!! info "Why this step"

    Episode 01 explains the design: [Close the network path](https://evekhm.github.io/all-about-agents/ep01_securing_agent_to_database.html#part-10) and [draw a data perimeter](https://evekhm.github.io/all-about-agents/ep01_securing_agent_to_database.html#part-11). Full configuration: [PSC and VPC Service Controls](https://evekhm.github.io/all-about-agents/ref/psc-and-vpc-sc.html).
Now the governed side begins, from the bottom up. You build a network with **no way out to the internet**: no Cloud NAT, no default `0.0.0.0/0` route, an egress firewall blocking raw UDP/TCP port 53, an authoritative empty Cloud DNS root zone (`.`) returning `NXDOMAIN` for non-allowlisted external hostnames to close **DNS tunneling (`T6`)**, and Cloud DNS query logging enabled on the VPC. Google services resolve to one private address (`10.255.0.10`), `metadata.google.internal` resolves explicitly to `169.254.169.254`, and the database resolves to `10.10.2.50`. Your laptop cannot reach this database directly, by design.

## 1. Provision the governed network and data tier

```bash
set -a && source .env && set +a
cd infra/terraform/02_governed_foundation
cat > terraform.tfvars <<EOT
org_id = "$ORG_ID"
region = "$REGION"
EOT
terraform init && terraform apply

export DATA_PROJECT=$(terraform output -raw data_mcp_project_id)
export NET_PROJECT=$(terraform output -raw net_host_project_id)
export DATA_REPO=$(terraform output -raw data_mcp_image_repo)
export DB_SETUP_SA=$(terraform output -raw db_setup_sa)
export CONN_NAME=$(terraform output -raw cloudsql_connection_name)
export DNS_NAME=$(terraform output -raw cloudsql_dns_name)
export SECRET_NAME=$(terraform output -raw pg_admin_password_secret)
export READ_USER=$(terraform output -raw toolbox_read_iam_user)
export WRITE_USER=$(terraform output -raw toolbox_write_iam_user)
cd ../../..
```

## 2. Build and run the VPC-internal database setup job

Because the database is reachable only over Private Service Connect inside the Shared VPC, a Cloud Run job in `data-mcp` runs with Direct VPC Egress into `ep01-services-subnet` (`--vpc-egress all-traffic`), verifies private DNS and blocked internet egress, connects via Cloud SQL Auth Proxy (`--psc`), loads `01_schema_and_seed.sql` and `02_views_and_roles.sql`, and grants the lab roles to the IAM database users:

```bash
gcloud builds submit --project "$DATA_PROJECT" --region "$REGION" \
  --config services/db_setup/cloudbuild.yaml \
  --substitutions _IMAGE="$DATA_REPO/db-setup:v1" .

gcloud run jobs deploy db-setup \
  --project "$DATA_PROJECT" --region "$REGION" \
  --image "$DATA_REPO/db-setup:v1" \
  --service-account "$DB_SETUP_SA" \
  --network "projects/$NET_PROJECT/global/networks/ep01-shared-vpc" \
  --subnet "projects/$NET_PROJECT/regions/$REGION/subnetworks/ep01-services-subnet" \
  --vpc-egress all-traffic \
  --set-env-vars "INSTANCE_CONNECTION_NAME=$CONN_NAME,INSTANCE_DNS_NAME=$DNS_NAME,TOOLBOX_READ_IAM_USER=$READ_USER,TOOLBOX_WRITE_IAM_USER=$WRITE_USER" \
  --set-secrets "PG_ADMIN_PASSWORD=${SECRET_NAME}:latest" \
  --max-retries 0 --task-timeout 180s

gcloud run jobs execute db-setup --project "$DATA_PROJECT" --region "$REGION" --wait
```

## You should see

- `cloudsql_psc_endpoint_ip = "10.10.2.50"`, with no public IP and no private-services peering on `ep01-orders-pg`.
- In the `db-setup` job logs:
  - `aiplatform.googleapis.com` and `probe.run.app` resolve to `10.255.0.10`;
  - the Cloud SQL instance DNS name resolves to `10.10.2.50`;
  - `leak-check.attacker.example` fails DNS resolution (`NET_CHECK dns_tunnel ... -> BLOCKED`), closing DNS tunneling;
  - `https://example.com` fails with `Errno 101 Network is unreachable`;
  - `SQL_LOADED 01_schema_and_seed.sql`, `SQL_LOADED 02_views_and_roles.sql`, `ROLES_GRANTED`, and `SQL_VERIFY orders=5 agent_orders_v=5`.
