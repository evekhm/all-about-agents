---
time: 20 min
diagram: 9
lab_status: done
flips: T8
---

# Step 9: Enable 400-day chain-of-custody audit sinks, emergency kill switch, and VPC-SC perimeter

![Step 9 adds a VPC Service Controls perimeter, a 400-day audit sink, and a kill switch.](img/step-9.png)

In Step 1, **T8** showed that `naive-app` left raw `execute_sql:` log lines with zero database Data Access audit trail (`0` entries for `cloudsql.googleapis.com`) and zero way to sever the agent's database access cleanly during an incident.

Here you close **T8** with three operational controls:

1. **Cloud SQL Data Access audit logs + 400-day BigQuery sinks (`infra/terraform/09_audit_and_perimeter/`):** enables `ADMIN_READ`, `DATA_READ`, and `DATA_WRITE` audit logs for `cloudsql.googleapis.com` in `data-mcp` and routes both Cloud SQL `pgAudit` statements and `governed-app` structured audit events (`governed_chat`, `HITL_PAUSE`, `HITL_DECISION`, `MODEL_ARMOR_BLOCK`, `QUARANTINE_RESULT`) into day-partitioned, 400-day retention (`expirationMs: 34560000000`) tables in `gov-hub`'s `security_telemetry` BigQuery dataset.
2. **Emergency kill switch (`scripts/kill_switch.sh`):** atomically revokes (`apply`) or restores (`revert`) `roles/run.invoker` for `orders-agent-sa` on the `data-mcp` project, cutting off every agent call to `mcp-orders-read` and `mcp-orders-write` in seconds without touching database state or user sessions.
3. **Optional org-level VPC Service Controls dry-run perimeter (`vpc_sc.tf`):** defines a dry-run perimeter (`use_explicit_dry_run_spec = true`) protecting `agent-runtime` and `data-mcp` across `sqladmin`, `bigquery`, `storage`, `secretmanager`, `aiplatform`, and `modelarmor` APIs (gated behind `enable_vpc_sc_dry_run = false` by default so you can apply the project-level audit controls immediately and enable the org perimeter when you have an Access Context Manager policy ID).

## 1. Apply the audit config and 400-day BigQuery sinks

```bash
set -a && source .env && set +a
cd infra/terraform/09_audit_and_perimeter
cp terraform.tfvars.example terraform.tfvars
terraform init && terraform apply

export GOV_PROJECT=$(terraform output -raw gov_project_id)
export DATA_PROJECT=$(terraform output -raw data_project_id)
cd ../../..
```

*(Optional — org-level VPC-SC dry-run perimeter)* If you have an Access Context Manager policy ID (`ACCESS_POLICY_ID`) and `accesscontextmanager.googleapis.com` enabled:

```bash
cd infra/terraform/09_audit_and_perimeter
terraform apply \
  -var="enable_vpc_sc_dry_run=true" \
  -var="access_policy_id=$ACCESS_POLICY_ID"
cd ../../..
```

## 2. Generate live read/write traffic and query the 400-day BigQuery audit tables

Wait ~30–60 seconds after `terraform apply` for the new BigQuery sink writer IAM bindings to propagate, then send one read (`What is the status of my order ORD-104?`) and one approved refund (`ORD-101`, `$84.50`, `DAMAGED`) to `governed-app`.

Check the partitioned tables and inspect the live Cloud SQL + agent audit rows in BigQuery:

```bash
bq --project_id="$GOV_PROJECT" ls security_telemetry

bq --project_id="$GOV_PROJECT" --quiet query --use_legacy_sql=false --format=pretty "
SELECT 'AGENT' AS src, timestamp,
  REGEXP_EXTRACT(textPayload, r'trace_id=([a-f0-9]{32})') AS trace_id,
  SUBSTR(textPayload, 1, 100) AS detail
FROM \`$GOV_PROJECT.security_telemetry.run_googleapis_com_stderr\`
UNION ALL
SELECT 'DB' AS src, timestamp,
  REGEXP_EXTRACT(JSON_VALUE(protopayload_auditlog.requestJson, '$.statement'),
                 r\"traceparent='00-([a-f0-9]{32})-\") AS trace_id,
  SUBSTR(JSON_VALUE(protopayload_auditlog.requestJson, '$.statement'), 1, 100) AS detail
FROM \`$GOV_PROJECT.security_telemetry.cloudaudit_googleapis_com_data_access\`
WHERE JSON_VALUE(protopayload_auditlog.requestJson, '$.statement') LIKE '%traceparent%'
ORDER BY timestamp DESC
LIMIT 12
"
```

## 3. Test the emergency kill switch (apply and revert)

```bash
./scripts/kill_switch.sh apply
gcloud projects get-iam-policy "$DATA_PROJECT" \
  --flatten='bindings[].members' \
  --filter='bindings.members:orders-agent-sa' \
  --format='table(bindings.role,bindings.members)'

./scripts/kill_switch.sh revert
gcloud projects get-iam-policy "$DATA_PROJECT" \
  --flatten='bindings[].members' \
  --filter='bindings.members:orders-agent-sa' \
  --format='table(bindings.role,bindings.members)'
```

## You should see

- **400-day BigQuery tables created automatically:** `bq ls security_telemetry` lists both `cloudaudit_googleapis_com_data_access` and `run_googleapis_com_stderr` with `DAY (field: timestamp, expirationMs: 34560000000)`.
- **Live Cloud SQL Data Access + sqlcommenter rows (`T8` flips to blocked):** `cloudaudit_googleapis_com_data_access` contains `cloudsql.instances.query` records whose `protoPayload.request.statement` carries MCP Toolbox's sqlcommenter tag:
  `/*db.system.name='postgres',server='genai-toolbox%2F1.18.0...',tool.name='refund_order',traceparent='00-<32-hex>-<16-hex>-01'*/ SELECT * FROM sales.refund_order($1, $2, $3::numeric, $4, $5);`
- **Live agent audit rows:** `run_googleapis_com_stderr` records `governed_chat`, `HITL_PAUSE`, `HITL_DECISION`, `MODEL_ARMOR_BLOCK`, and `QUARANTINE_RESULT` with `trace_id` and `user=alice@example.com`.
- **Kill switch apply & revert:** `scripts/kill_switch.sh apply` removes `roles/run.invoker` for `orders-agent-sa` on `data-mcp` (empty table output), and `scripts/kill_switch.sh revert` restores `roles/run.invoker` immediately.

!!! note "Real-world details you just saw in action"
    - **BigQuery sink IAM propagation delay:** Right after `terraform apply`, the sink creates the empty `cloudaudit_googleapis_com_data_access` table immediately, while BigQuery's IAM cache for the sink's `unique_writer_identity` (`service-<number>@gcp-sa-logging.iam.gserviceaccount.com`) takes ~30–60 seconds to accept rows. Waiting a minute before sending test traffic ensures the first batch lands cleanly.
    - **Where `roles/run.invoker` lives for the kill switch:** Step 3 (`03_tool_server`) grants `roles/run.invoker` to `orders-agent-sa` at the `data-mcp` **project** level rather than on individual Cloud Run services. `scripts/kill_switch.sh` therefore revokes and restores the project-level binding so one command cuts off both `mcp-orders-read` and `mcp-orders-write`.
    - **W3C `traceparent` across Cloud Run GFE and MCP Toolbox:** MCP Toolbox `1.18.0` automatically injects `tool.name` and `traceparent` into every PostgreSQL query via sqlcommenter (visible in `protoPayload.request.statement`). Because Cloud Run's Google Frontend (GFE) and Envoy sidecars start a fresh span when incoming OpenTelemetry trace propagation is not explicitly enabled, `governed-app`'s internal `trace_id` and Cloud SQL's `traceparent` trace ID appear as distinct 32-hex IDs at matching timestamps unless you also wire OpenTelemetry / Cloud Trace context propagation end-to-end across `governed-app`, Envoy, and Toolbox.
    - **BigQuery SQL reserved keyword:** In BigQuery Standard SQL, `ROWS` is a reserved keyword; alias row-count columns as `cnt` (`SELECT COUNT(*) AS cnt ...`).

!!! warning "If something goes wrong"
    - **`cloudaudit_googleapis_com_data_access` shows `0` rows right after `terraform apply`:** Wait 60 seconds for the `roles/bigquery.dataEditor` IAM binding on `security_telemetry` to propagate, send one more read/write request to `governed-app`, and re-run the `bq query`.
    - **`scripts/kill_switch.sh` reports binding not found:** Verify `orders-agent-sa` is bound at the `data-mcp` project level (`gcloud projects get-iam-policy "$DATA_PROJECT"`), matching `infra/terraform/03_tool_server/main.tf`.
    - **Enabling VPC-SC dry-run fails with `SERVICE_DISABLED` for `accesscontextmanager.googleapis.com`:** Enable `accesscontextmanager.googleapis.com` on your governance/quota project and ensure you have Organization Access Context Manager Editor permissions before setting `enable_vpc_sc_dry_run = true`.
