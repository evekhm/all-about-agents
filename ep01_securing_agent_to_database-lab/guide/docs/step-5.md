---
time: 30 min
diagram: 5
lab_status: done
flips: T5
---

# Step 5: Add Keycloak RFC 8693 token exchange and Envoy `ext_authz`

![Step 5 adds Keycloak RFC 8693 token exchange and a fail-closed Envoy ext_authz sidecar in front of MCP Toolbox.](img/step-5.png)

In Step 3, `governed-app` minted its own local test JWT. In a real system, the agent should never forward the user's sign-in token (`Token_in`) straight to a backend tool server, and each tool server should reject any token not explicitly minted for it. Here you deploy **Keycloak** inside the Shared VPC to perform RFC 8693 token exchange (`Token_in` -> 300-second `Token_obo` locked to `orders-read-mcp` or `orders-write-mcp` with `act.sub`), and place a fail-closed **Envoy `ext_authz`** sidecar in front of both MCP Toolbox services.

> **Lab-only note:** The lab's Keycloak container uses in-memory storage (`dev-mem`), `KC_HOSTNAME_STRICT=false`, seeded demo accounts in `realm-ep01.json`, and the OAuth `password` grant so you can run without standing up an external IdP database. Production deployments use an external PostgreSQL backend, strict hostnames, Secret Manager for every client secret, and OIDC Authorization Code + PKCE.

## 1. Provision `05_identity_exchange` (IAM + Secret Manager admin password)

```bash
source scripts/env.sh
cd infra/terraform/05_identity_exchange
cat > terraform.tfvars <<EOT
region = "$REGION"
EOT
terraform init && terraform apply
cd ../../..
source scripts/env.sh
```

## 2. Build and deploy internal Keycloak in `gov-hub`

```bash
export GOV_REPO=$(terraform -chdir=infra/terraform/05_identity_exchange output -raw gov_image_repo)
export KEYCLOAK_SA=$(terraform -chdir=infra/terraform/05_identity_exchange output -raw keycloak_sa)

gcloud builds submit --project "$GOV_PROJECT" --region "$REGION" \
  --config services/keycloak/cloudbuild.yaml \
  --substitutions _IMAGE="$GOV_REPO/keycloak:step5" .

gcloud run deploy keycloak \
  --project "$GOV_PROJECT" --region "$REGION" \
  --image "$GOV_REPO/keycloak:step5" \
  --service-account "$KEYCLOAK_SA" \
  --ingress internal --no-allow-unauthenticated \
  --network "projects/$NET_PROJECT/global/networks/ep01-shared-vpc" \
  --subnet "projects/$NET_PROJECT/regions/$REGION/subnetworks/ep01-services-subnet" \
  --vpc-egress all-traffic \
  --port 8080 --memory 1Gi --min-instances 1 --max-instances 1 \
  --set-env-vars "KC_BOOTSTRAP_ADMIN_USERNAME=admin" \
  --set-secrets "KC_BOOTSTRAP_ADMIN_PASSWORD=ep01-keycloak-admin-password:latest"

source scripts/env.sh
```

## 3. Upgrade `mcp-orders-read` & `mcp-orders-write` with Envoy `ext_authz` and redeploy `governed-app`

```bash
export DATA_REPO=$(terraform -chdir=infra/terraform/03_tool_server output -raw data_image_repo)
export TOOLBOX_READ_SA=$(terraform -chdir=infra/terraform/03_tool_server output -raw toolbox_read_sa)
export TOOLBOX_WRITE_SA=$(terraform -chdir=infra/terraform/03_tool_server output -raw toolbox_write_sa)
export CLOUDSQL_CONN=$(terraform -chdir=infra/terraform/02_governed_foundation output -raw cloudsql_connection_name)

gcloud builds submit --project "$DATA_PROJECT" --region "$REGION" \
  --config services/mcp_toolbox/cloudbuild.envoy.yaml \
  --substitutions _IMAGE="$DATA_REPO/envoy-mcp-ingress:step5" .

gcloud builds submit --project "$DATA_PROJECT" --region "$REGION" \
  --config services/mcp_toolbox/cloudbuild.guard.yaml \
  --substitutions _IMAGE="$DATA_REPO/mcp-ingress-guard:step5" .

envsubst < services/mcp_toolbox/service.read.step5.yaml.tmpl > /tmp/mcp-read-step5.yaml
envsubst < services/mcp_toolbox/service.write.step5.yaml.tmpl > /tmp/mcp-write-step5.yaml
gcloud run services replace /tmp/mcp-read-step5.yaml --project "$DATA_PROJECT" --region "$REGION"
gcloud run services replace /tmp/mcp-write-step5.yaml --project "$DATA_PROJECT" --region "$REGION"

gcloud builds submit --project "$AGENT_PROJECT" --region "$REGION" \
  --config services/governed_app/cloudbuild.yaml \
  --substitutions _IMAGE="$AGENT_REPO/governed-app:step5" .

gcloud run services update governed-app \
  --project "$AGENT_PROJECT" --region "$REGION" \
  --image "$AGENT_REPO/governed-app:step5" \
  --update-env-vars "KEYCLOAK_URL=$KEYCLOAK_URL,KEYCLOAK_REALM=ep01,MCP_READ_AUDIENCE=orders-read-mcp"
```

## 4. Re-run T5 (token passthrough & cross-service replay) from inside the VPC

Because `mcp-orders-read` and `mcp-orders-write` accept internal VPC traffic only, run the verification job inside the Shared VPC:

```bash
./scripts/verify_step.sh step5
```

## You should see

- **Raw `Token_in` passthrough rejected (`T5` flips to blocked):** `T5 RAW_TOKEN_IN_TO_READ : 403` (`audience mismatch`) from `envoy-mcp-ingress` `ext_authz`.
- **Cross-service replay rejected:** presenting a read-scoped `Token_obo` (`aud=orders-read-mcp`) to `mcp-orders-write` returns `T5 READ_OBO_TO_WRITE : 403`.
- **Valid exchanged `Token_obo` succeeds:** `governed-app` exchanges `Token_in` -> 300s `Token_obo` (`act.sub=spiffe://ep01/orders-agent`) and returns Alice's orders cleanly.

See [Appendix: Cloud implementation notes](engineering-notes.md#cross-project-shared-vpc-internal-ingress-and-keycloak-2680-step-5) for Shared VPC `--ingress internal` details.
