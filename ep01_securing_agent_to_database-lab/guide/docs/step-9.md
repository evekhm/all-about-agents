---
time: 20 min
diagram: 9
lab_status: done
flips: T8
---

# Step 9: Enable 400-day audit sinks, BigQuery Agent Analytics, kill switch, and VPC-SC perimeter

![Step 9 adds a VPC Service Controls perimeter, a 400-day audit sink, and a kill switch.](img/step-9.png)


!!! info "Why this step"

    Episode 01 explains the design: [See every call and be able to stop it](https://evekhm.github.io/all-about-agents/ep01_securing_agent_to_database.html#part-13) and [the data perimeter](https://evekhm.github.io/all-about-agents/ep01_securing_agent_to_database.html#part-11). Full configuration: [audit and the kill switch](https://evekhm.github.io/all-about-agents/ref/audit-and-containment.html).

In Step 1, `naive-app` left raw `execute_sql:` log lines with **0** Cloud SQL Data Access audit entries and no way to sever database access during an incident (**T8**). Here you turn on Cloud SQL Data Access audit logging (`ADMIN_READ`, `DATA_READ`, `DATA_WRITE`), route database statements and agent logs into the **400-day** BigQuery dataset (`security_telemetry`), enable ADK's `BigQueryAgentAnalyticsPlugin` on `governed-app` to stream structured `agent_events` (with W3C `trace_id`), and test a reversible emergency kill switch (`scripts/kill_switch.sh`).

> **How chain-of-custody correlation works:** Cloud SQL `pgAudit` logs the shared IAM database user (`toolbox_read_sa` / `toolbox_write_sa`), while MCP Toolbox (`--sql-commenter --telemetry-gcp`) tags every executed SQL statement with `tool.name` and W3C `traceparent`. Enabling `BigQueryAgentAnalyticsPlugin` (`service.step9.yaml.tmpl`) writes `security_telemetry.agent_events` keyed by `trace_id` so `db/bigquery/03_chain_of_custody.sql` can join agent turns directly to database SQL. A fallback timestamp-window query over `run_googleapis_com_stderr` is also included below when comparing Cloud Run GFE trace boundaries.

## 1. Apply the audit config, BigQuery sinks, and redeploy `governed-app` with Agent Analytics

```bash
source scripts/env.sh
cd infra/terraform/09_audit_and_perimeter
cat > terraform.tfvars <<EOT
region                = "$REGION"
enable_vpc_sc_dry_run = false
access_policy_id      = ""
EOT
terraform init && terraform apply
cd ../../..
source scripts/env.sh

envsubst < services/governed_app/service.step9.yaml.tmpl > /tmp/governed-step9.yaml
gcloud run services replace /tmp/governed-step9.yaml \
  --project "$AGENT_PROJECT" --region "$REGION"
```

*(Optional — org-level VPC-SC dry-run perimeter)* If you have `accesscontextmanager.googleapis.com` enabled and an org Access Policy ID (`ACCESS_POLICY_ID`):

```bash
terraform -chdir=infra/terraform/09_audit_and_perimeter apply \
  -var="enable_vpc_sc_dry_run=true" \
  -var="access_policy_id=$ACCESS_POLICY_ID"
```

## 2. Generate traffic and run the BigQuery chain-of-custody query

Wait ~60 seconds for the new BigQuery sink writer IAM bindings to propagate, send one read (`What is the status of my order ORD-104?`) in `$GOVERNED_URL`, and query `security_telemetry`:

```bash
bq --project_id="$GOV_PROJECT" ls security_telemetry

# Primary join (BigQueryAgentAnalyticsPlugin agent_events <-> Cloud SQL pgAudit on trace_id):
GOV_PROJECT_ID="$GOV_PROJECT" envsubst '$GOV_PROJECT_ID' < db/bigquery/03_chain_of_custody.sql \
  | bq --project_id="$GOV_PROJECT" --quiet query --use_legacy_sql=false --format=pretty

# Fallback timestamp-window correlation (Cloud Run stderr <-> Cloud SQL pgAudit):
bq --project_id="$GOV_PROJECT" --quiet query --use_legacy_sql=false --format=pretty "
WITH agent_turns AS (
  SELECT
    timestamp AS agent_ts,
    REGEXP_EXTRACT(textPayload, r'trace_id=([a-f0-9]{32})') AS agent_trace_id,
    REGEXP_EXTRACT(textPayload, r'user=([^\s]+)') AS verified_human_caller,
    REGEXP_EXTRACT(textPayload, r\"'tool': '([^']+)'\") AS agent_tool
  FROM \`$GOV_PROJECT.security_telemetry.run_googleapis_com_stderr\`
  WHERE timestamp >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 24 HOUR)
),
db_sql AS (
  SELECT
    timestamp AS db_ts,
    REGEXP_EXTRACT(JSON_VALUE(protopayload_auditlog.requestJson, '$.statement'), r\"traceparent='00-([a-f0-9]{32})-\") AS db_trace_id,
    REGEXP_EXTRACT(JSON_VALUE(protopayload_auditlog.requestJson, '$.statement'), r\"tool\.name='([^']+)'\") AS db_tool
  FROM \`$GOV_PROJECT.security_telemetry.cloudaudit_googleapis_com_data_access\`
  WHERE timestamp >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 24 HOUR)
    AND JSON_VALUE(protopayload_auditlog.requestJson, '$.statement') LIKE '%traceparent%'
)
SELECT
  a.agent_ts, a.verified_human_caller, d.db_tool,
  a.agent_trace_id, d.db_trace_id,
  ABS(TIMESTAMP_DIFF(a.agent_ts, d.db_ts, SECOND)) AS delta_sec
FROM agent_turns AS a
JOIN db_sql AS d
  ON ABS(TIMESTAMP_DIFF(a.agent_ts, d.db_ts, SECOND)) <= 10
  AND (a.agent_tool IS NULL OR a.agent_tool = d.db_tool)
ORDER BY a.agent_ts DESC
LIMIT 5
"
```

## 3. Test the emergency kill switch (apply, verify failure, and revert)

```bash
./scripts/kill_switch.sh apply
```

Wait 1–2 minutes for IAM revocation to propagate, then send `What is the status of my order ORD-104?` in `$GOVERNED_URL` (or run `./scripts/verify_step.sh step9`): the agent call to `mcp-orders-read` fails with **HTTP 403** (`roles/run.invoker` revoked on `data-mcp`). Restore normal operation with:

```bash
./scripts/kill_switch.sh revert
```

> **Note:** Because `infra/terraform/03_tool_server` owns this IAM binding, running `terraform apply` in `03_tool_server` will quietly restore it unless you remove it there as well.

## You should see

- **400-day BigQuery tables:** `cloudaudit_googleapis_com_data_access`, `run_googleapis_com_stderr`, and `agent_events` with `DAY (field: timestamp, expirationMs: 34560000000)`.
- **Correlated audit rows:** `verified_human_caller` (`alice@example.com`) joins to `db_tool` (`get_order`, `list_my_orders`, `refund_order`) via `trace_id` (or within `delta_sec <= 10` in the stderr fallback query).
- **Kill switch verified:** `apply` cuts off agent-to-MCP calls (`HTTP 403`) after IAM propagation; `revert` restores access.

Want to explore the BigQuery Workforce Identity Federation path or managed **Track B** (`AgentRuntime` + `AgentGateway`)? Continue to [Optional extensions](optional-extensions.md), or proceed directly to [Clean up](clean-up.md).

See [Appendix: Cloud implementation notes](engineering-notes.md#cloud-sql-data-access-audit-logs-otel-propagation-and-kill-switch-step-9) for BigQuery sink IAM propagation and OpenTelemetry `traceparent` notes.
