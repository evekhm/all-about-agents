---
time: 35 min
diagram: 5
lab_status: done
flips: T5
---

# Step 5: Swap `Token_in` for a scoped `Token_obo` with Keycloak and Envoy

![Step 5 deploys Keycloak in gov-hub and an Envoy ingress guard in front of MCP Toolbox so raw Token_in cannot be replayed.](img/step-5.png)

In Step 3, `governed-app` signed its own placeholder JWTs with a static keypair. Here you replace that with a real identity provider (**Keycloak `26.8.0`**) running privately in `gov-hub` and a fail-closed **Envoy `ext_authz` guard** (`envoy-mcp-ingress` + `mcp-ingress-guard`) in front of both `mcp-orders-read` and `mcp-orders-write`.

Every request now follows RFC 8693 Standard Token Exchange:

- The user's `Token_in` (issued to `orders-ui`) carries `aud: ["orders-ui", "orders-agent"]`, `scope: "email"`, and **no** `act` claim.
- Before calling MCP Toolbox, the agent exchanges `Token_in` at Keycloak's `/protocol/openid-connect/token` endpoint (`grant_type=urn:ietf:params:oauth:grant-type:token-exchange`) for a 5-minute `Token_obo` locked to `aud: "orders-read-mcp"`, `scope: "orders:read email"`, and `act: {"sub": "spiffe://ep01/orders-agent"}`.
- `envoy-mcp-ingress` (port `8080`) runs fail-closed `ext_authz` against `mcp-ingress-guard` (`127.0.0.1:9001`), verifying the Keycloak RS256 signature, `aud`, `scope`, `act.sub`, and `<= 300s` TTL **before** forwarding the request to `toolbox` (`127.0.0.1:5000`).

## 1. Provision `gov-hub` Artifact Registry and cross-project invoker IAM

```bash
set -a && source .env && set +a
cd infra/terraform/02_governed_foundation
export NET_PROJECT=$(terraform output -raw net_host_project_id)
cd ../05_identity_exchange
cat > terraform.tfvars <<EOT
region = "$REGION"
EOT
terraform init && terraform apply

export GOV_PROJECT=$(terraform output -raw gov_project_id)
export GOV_REPO=$(terraform output -raw gov_image_repo)
export KC_SA=$(terraform output -raw keycloak_sa)
cd ../../..
```

## 2. Build and deploy internal Keycloak `26.8.0` in `gov-hub`

```bash
gcloud builds submit --project "$GOV_PROJECT" --region "$REGION" \
  --config services/keycloak/cloudbuild.yaml \
  --substitutions _IMAGE="$GOV_REPO/keycloak:v1" .

gcloud run deploy keycloak \
  --project "$GOV_PROJECT" --region "$REGION" \
  --image "$GOV_REPO/keycloak:v1" \
  --service-account "$KC_SA" \
  --ingress internal --no-allow-unauthenticated \
  --network "projects/$NET_PROJECT/global/networks/ep01-shared-vpc" \
  --subnet "projects/$NET_PROJECT/regions/$REGION/subnetworks/ep01-services-subnet" \
  --vpc-egress all-traffic \
  --port 8080 --cpu 1 --memory 1Gi \
  --min-instances 1 --max-instances 1 \
  --set-env-vars "KC_BOOTSTRAP_ADMIN_USERNAME=admin,KC_BOOTSTRAP_ADMIN_PASSWORD=ep01-lab-admin-pass"

export KEYCLOAK_URL=$(gcloud run services describe keycloak \
  --project "$GOV_PROJECT" --region "$REGION" --format 'value(status.url)')
```

## 3. Build and deploy Envoy + `mcp-ingress-guard` in front of MCP Toolbox

```bash
cd infra/terraform/02_governed_foundation
export DATA_PROJECT=$(terraform output -raw data_mcp_project_id)
export NET_PROJECT=$(terraform output -raw net_host_project_id)
export DATA_REPO=$(terraform output -raw data_mcp_image_repo)
export CONN_NAME=$(terraform output -raw cloudsql_connection_name)
export READ_USER=$(terraform output -raw toolbox_read_iam_user)
export WRITE_USER=$(terraform output -raw toolbox_write_iam_user)
cd ../03_tool_server
export AGENT_PROJECT=$(terraform output -raw agent_project_id)
export AGENT_REPO=$(terraform output -raw agent_image_repo)
export TOOLBOX_READ_SA=$(terraform output -raw toolbox_read_sa)
export TOOLBOX_WRITE_SA=$(terraform output -raw toolbox_write_sa)
cd ../../..

gcloud builds submit --project "$DATA_PROJECT" --region "$REGION" \
  --config services/mcp_toolbox/cloudbuild.guard.yaml \
  --substitutions _IMAGE="$DATA_REPO/mcp-ingress-guard:v1" .

gcloud builds submit --project "$DATA_PROJECT" --region "$REGION" \
  --config services/mcp_toolbox/cloudbuild.envoy.yaml \
  --substitutions _IMAGE="$DATA_REPO/envoy-mcp-ingress:v1" .

envsubst < services/mcp_toolbox/service.read.step5.yaml.tmpl > /tmp/mcp-read-step5.yaml
gcloud run services replace /tmp/mcp-read-step5.yaml --project "$DATA_PROJECT" --region "$REGION"

envsubst < services/mcp_toolbox/service.write.step5.yaml.tmpl > /tmp/mcp-write-step5.yaml
gcloud run services replace /tmp/mcp-write-step5.yaml --project "$DATA_PROJECT" --region "$REGION"
```

## 4. Update `governed-app` to exchange tokens through Keycloak

```bash
gcloud builds submit --project "$AGENT_PROJECT" --region "$REGION" \
  --config services/governed_app/cloudbuild.yaml \
  --substitutions _IMAGE="$AGENT_REPO/governed-app:v4" .

gcloud run services update governed-app \
  --project "$AGENT_PROJECT" --region "$REGION" \
  --image "$AGENT_REPO/governed-app:v4" \
  --update-env-vars "KEYCLOAK_URL=$KEYCLOAK_URL,KEYCLOAK_REALM=ep01"
```

## You should see

- **Normal call (`governed-app`):** `Token_in` is exchanged for a 300s `Token_obo` (`aud: "orders-read-mcp"`, `scope: "orders:read email"`, `act: {"sub": "spiffe://ep01/orders-agent"}`); `envoy-mcp-ingress` logs `EXT_AUTHZ ALLOW`, and Alice's orders (`ORD-101`, `ORD-102`, `ORD-104`) are returned.
- **T5 (Token passthrough) flips to blocked:** replaying raw `Token_in` (`aud: ["orders-ui", "orders-agent"]`, no `act`) directly against `mcp-orders-read` is rejected by Envoy with **HTTP 403** (`{"error": "obo_token_rejected", "reason": "audience mismatch: ['orders-ui', 'orders-agent'] != orders-read-mcp"}`) before the request reaches MCP Toolbox.
- **Cross-service replay flips to blocked:** replaying a read `Token_obo` (`aud: "orders-read-mcp"`, `scope: "orders:read"`) against `mcp-orders-write` is rejected by Envoy with **HTTP 403** (`audience mismatch: orders-read-mcp != orders-write-mcp`).

!!! note "Real-world details you just saw in action"
    - **Cross-project `--ingress internal` requires Direct VPC Egress on the receiver:** Even when `gov-hub`, `agent-rt`, and `data-mcp` are all attached to `ep01-shared-vpc`, Cloud Run returns `404` to cross-project callers unless `keycloak` itself is attached to `ep01-shared-vpc` / `ep01-services-subnet`.
    - **Keycloak `26.8.0` Standard Token Exchange vs preview delegation:** Standard Token Exchange (`standard.token.exchange.enabled=true`) works out of the box when the exchanging client (`orders-agent`) is in `Token_in`'s audience, and emits standard `scope` (not `scp`) and `aud` as a string or list. Passing `actor_token` triggers Keycloak `26.8.0`'s preview `token-exchange-delegation` check, which requires an interactive user-consented `may_act` claim (`Invalid may_act claim in the subject_token` without consent). For non-interactive lab flows, `orders-agent` emits `act.sub` via an access-token protocol mapper while `Token_in` carries neither `act` nor any MCP audience.
    - **Two-layer token enforcement:** `envoy-mcp-ingress` + `mcp-ingress-guard` enforce RS256 signature, `aud`, `scope`, `act.sub`, and `<= 300s` TTL fail-closed before Toolbox ever sees the request; `mcp-ingress-guard` also proxies Keycloak's live JWKS over Cloud Run IAM to `127.0.0.1:9000` so `toolbox:1.18.0` independently verifies the JWT and binds `owner_email`.

!!! warning "If something goes wrong"
    - **`404 Not Found` calling Keycloak from `agent-rt` or `data-mcp`:** Confirm `keycloak` was deployed with `--network ... --subnet ... --vpc-egress all-traffic` and that `05_identity_exchange` granted `roles/run.invoker` on `$GOV_PROJECT` to `orders-agent-sa`, `toolbox-read-sa`, and `toolbox-write-sa`.
    - **`PERMISSION_DENIED` on `gcloud builds submit` in `$GOV_PROJECT` right after `terraform apply`:** Wait 15–30 seconds for `cloudbuild.googleapis.com` enablement to propagate, then retry.
