---
time: 40 min
lab_status: optional
---

# Optional extensions: BigQuery Workforce Federation & Track B (Managed Agent Gateway)

The core Track A lab (Steps 0–9) verifies every threat (`T1`–`T8`) on Cloud Run + self-managed Envoy + Cloud SQL. This optional page documents two advanced extensions built into the repository for learners with organization-level IAM and Vertex AI Agent Runtime access.

## Extension A: BigQuery read-only path with Workforce Identity Federation (`SESSION_USER()`)

In Episode 01, BigQuery row-level security evaluates `SESSION_USER()` directly inside BigQuery using federated corporate identity (Keycloak OIDC -> Google Cloud STS -> Workforce Identity Pool).

### 1. Load the BigQuery schema, synthetic rows, and row access policy

`02_governed_foundation` already created the `sales` and `agent_views` datasets in `$DATA_PROJECT`. Load the SQL files:

```bash
source scripts/env.sh

bq --project_id="$DATA_PROJECT" query --use_legacy_sql=false < db/bigquery/01_schema_and_seed.sql
bq --project_id="$DATA_PROJECT" query --use_legacy_sql=false < db/bigquery/02_row_access_policy.sql
```

### 2. Provision the org-level Workforce Identity Pool (optional)

Requires `roles/iam.workforcePoolAdmin` at the organization level and a Keycloak issuer URL reachable by Google STS (or a corporate OIDC IdP):

```bash
cd infra/terraform/02_governed_foundation
terraform apply \
  -var="org_id=$ORG_ID" \
  -var="region=$REGION" \
  -var="enable_workforce_federation=true" \
  -var="corp_idp_issuer_uri=$KEYCLOAK_URL/realms/ep01" \
  -var="corp_idp_client_id=orders-agent"
cd ../../..
```

Once federated users exchange OIDC tokens via Google Cloud STS (`sts.googleapis.com/v1/token`), BigQuery queries against `sales.orders` enforce `CREATE OR REPLACE ROW ACCESS POLICY customer_isolation ... FILTER USING (owner_email = SESSION_USER())` natively inside the query engine.

---

## Extension B: Track B (Managed `AgentRuntime` + `AgentGateway` + `AuthzExtension`)

Track B replaces the self-managed Envoy + `tokenx` sidecars with Google-managed **Agent Gateway** (`240.0.0.2:443`, SPIFFE mTLS `AGENT_IDENTITY`), **Agent Registry**, and an out-of-process **`AuthzExtension`** (`policyProfile: REQUEST_AUTHZ`) performing gateway-side token injection outside the `AgentRuntime` container.

The live sandbox spike verifying `AgentGateway` + `AuthzExtension` (`REQUEST_AUTHZ` vs `CONTENT_AUTHZ`, Regional Internal ALB `--protocol=HTTP2`, `TrustConfig`, and `.mtls.googleapis.com` Agent Registry entries) is documented with reproducible CLI commands in:

- [docs/01_GATEWAY_INJECTION_SPIKE.md](https://github.com/evekhm/all-about-agents/blob/main/ep01_securing_agent_to_database-lab/docs/01_GATEWAY_INJECTION_SPIKE.md)
- [docs/02_ENVOY_AND_AGENT_GATEWAY_MECHANICS.md](https://github.com/evekhm/all-about-agents/blob/main/ep01_securing_agent_to_database-lab/docs/02_ENVOY_AND_AGENT_GATEWAY_MECHANICS.md)

The Shared VPC in `02_governed_foundation/network.tf` already provisions the `/26` PSC-I subnet (`ep01-psc-attach-subnet`, `10.10.1.0/26`) and `ep01-psc-agw` Network Attachment required by `AgentConnectivityTemplate`.
