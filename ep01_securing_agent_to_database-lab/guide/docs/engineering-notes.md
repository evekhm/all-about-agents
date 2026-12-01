---
time: 10 min
lab_status: ready
---

# Appendix: Cloud implementation notes

Every step in this lab was run live on Google Cloud. The notes below collect the platform-specific behaviors we encountered and solved along the way, kept out of the main step walkthroughs so each step stays readable.

## MCP Toolbox `1.18.0` and Cloud Run sidecars (Step 3)

- **`_meta["toolbox/authParam"]` schema stripping:** MCP Toolbox `1.18.0` enforces `authServices`-bound parameters server-side, while still listing the parameter in `/mcp` `tools/list` alongside `_meta["toolbox/authParam"]`. Generic MCP clients such as ADK `McpToolset` do not strip that Toolbox extension automatically; `ToolboxMcpToolset` in `services/agent/mcp_client.py` removes those keys from the model-visible schema.
- **Placeholder password with IAM auth:** Toolbox's `postgres` source validator rejects an empty `password` even when `cloud-sql-proxy --auto-iam-authn` handles authentication; `config/tools.*.yaml` passes a non-empty placeholder string.
- **Sidecar bind address:** Cloud Run TCP startup probes dial the pod IP rather than `127.0.0.1`, so `cloud-sql-proxy` and `jwks-sidecar` bind `0.0.0.0` while Toolbox connects via `127.0.0.1`.

## Cloud SQL `FORCE ROW LEVEL SECURITY` and `SECURITY DEFINER` (Step 4)

- On Cloud SQL PostgreSQL, `postgres` is `cloudsqlsuperuser` (`rolbypassrls = false`), so `FORCE ROW LEVEL SECURITY` on `sales.orders` also applies inside `SECURITY DEFINER` functions owned by `postgres`. `db/postgres/03_rls_and_procs.sql` adds an explicit `refund_proc_owner_isolation` policy for `postgres` and calls `set_config('app.current_user_email', p_owner_email, true)` inside `sales.refund_order`.

## Cross-project Shared VPC internal ingress and Keycloak `26.8.0` (Step 5)

- **Shared VPC `--ingress internal`:** A Cloud Run service in `gov-hub` (`keycloak`) with `--ingress internal` returns `404` to callers in `agent-rt` unless `keycloak` is also attached to the Shared VPC via Direct VPC Egress (`--network ep01-shared-vpc --subnet ep01-services-subnet`).
- **Standard Token Exchange:** Keycloak `26.8.0` supports RFC 8693 Standard Token Exchange out of the box when `orders-agent` is in `Token_in`'s audience. The preview `token-exchange-delegation` feature is disabled in `services/keycloak/Dockerfile`.
- **Lab-only Keycloak settings:** `dev-mem` storage, `KC_HOSTNAME_STRICT=false`, seeded demo accounts in `realm-ep01.json`, and the OAuth `password` grant in `governed-app` are **lab-only** shortcuts. Production systems must use an external PostgreSQL backend, strict hostnames, Secret Manager for all client secrets, and OIDC Authorization Code + PKCE (never the deprecated `password` grant).

## Two Envoy sidecars in one Cloud Run pod (Step 6)

- Containers in a Cloud Run pod share a network namespace, so running two Envoy processes with the default `--base-id 0` fails with `unable to bind domain socket with base_id=0, errno=98`. `envoy-agent-ingress` passes `--base-id 1`.

## Model Armor Regional Endpoint (`*.rep.googleapis.com`) over PSC (Step 7)

- **Regional HTTPS PSC NEG + Internal ALB:** Model Armor uses a 3-level Regional Endpoint (`modelarmor.<region>.rep.googleapis.com`). The global `all-apis` PSC IP (`10.255.0.10`) serves a `*.googleapis.com` wildcard certificate that fails hostname verification for 3-level `*.rep.googleapis.com`, and Model Armor rejects HTTP ALB frontends (`403 SSL is required`). `infra/terraform/07_screening` exposes it privately (zero NAT, zero default route) via a Regional PSC NEG behind a Regional Internal HTTPS ALB (`10.10.2.60:443`) with its CA certificate mounted from Secret Manager (`MODEL_ARMOR_CA_CERT_PEM`).
- **`sanitizeUserPrompt` for tool outputs:** Model Armor executes `pi_and_jailbreak` on `sanitizeUserPrompt` (not `sanitizeModelResponse`). `after_tool_callback` unwraps ADK's Pydantic `CallToolResult` and inner JSON and screens each leaf string field (`len >= 16`) individually via `sanitizeUserPrompt` to prevent JSON escaping and multi-column confidence dilution.
- **HTTP 400 vs HTTP 503:** Policy matches (`MATCH_FOUND`) return **HTTP 400** (`blocked_by_model_armor`); API or network failures return **HTTP 503** (`model_armor_unavailable`), still failing closed.

## ADK `2.15.1` Workflows on Vertex AI (Step 8)

- **Pydantic `ge=0.01` vs `gt=0`:** `google-genai` 2.34's Vertex AI `types.Schema` rejects JSON Schema `exclusiveMinimum` (emitted by `Field(gt=0)`) with `extra_forbidden`. Use `Field(ge=0.01, le=500.0)`.
- **`InMemorySessionService.get_session()` copy semantics:** `get_session()` returns a deep copy, so state changes outside an ADK event `state_delta` do not persist across HTTP requests. `governed-app` passes `state_delta` on `RequestInput` resume and sets `maxScale: "1"` in `service.step8.yaml.tmpl` (production uses Vertex AI Agent Engine Sessions or PostgreSQL/Spanner).
- **Idempotency & dual control:** `idempotency_key` hashes `(verified_caller, order_id, amount_usd, "refund")` so a legitimately different refund amount on the same order gets a distinct key. In this lab, the signed-in learner approves the refund directly; in production, high-value writes require a second reviewer (dual control / RBAC).

## Cloud SQL Data Access audit logs and kill switch (Step 9)

- **BigQuery sink IAM propagation:** Allow ~30–60 seconds after `terraform apply` for the sink's `roles/bigquery.dataEditor` binding on `security_telemetry` to propagate before sending test traffic.
- **Timestamp + tool-name correlation:** MCP Toolbox `1.18.0` automatically injects sqlcommenter `tool.name` and `traceparent` into `protoPayload.request.statement`, while generating its own trace span unless full OpenTelemetry propagation is enabled on Toolbox, and Cloud SQL logs the shared IAM DB user (`toolbox_read_sa`/`toolbox_write_sa`). Step 9 therefore correlates agent turns and Cloud SQL statements by timestamp window + tool name (honestly marked as partly closed until full OTel propagation is wired).
- **Kill switch IAM latency and Terraform ownership:** `scripts/kill_switch.sh` revokes `roles/run.invoker` for `orders-agent-sa` on `data-mcp`. IAM revocation can take 1–2 minutes to propagate globally, and running `terraform apply` in `03_tool_server` will restore the binding unless you remove it there too.
