---
time: 10 min
lab_status: ready
---

# Appendix: Cloud implementation notes

Every step in this lab was run live on Google Cloud (with local security hardening extensions noted clearly in `PROGRESS.md`). The notes below collect the platform-specific behaviors encountered and solved along the way, kept out of the main step walkthroughs so each step stays readable.

## Blocking DNS tunneling inside a Shared VPC (Step 2)

- **Why removing `0.0.0.0/0` alone leaves DNS open:** Deleting the default internet route blocks direct TCP/HTTP connections (`Errno 101 Network is unreachable`), while the VPC metadata resolver (`169.254.169.254`) continues resolving external domains recursively unless constrained.
- **Root private zone + explicit `google.internal.` preservation:** `infra/terraform/02_governed_foundation/network.tf` binds an empty authoritative private zone for `.` (`ep01-block-external-dns-root`) returning `NXDOMAIN` for every domain outside the explicit private zones (`googleapis.com.`, `run.app.`, `internal.corp.`, and the Cloud SQL PSC zone), binds an explicit `google.internal.` zone pointing `metadata.google.internal.` to `169.254.169.254` so Cloud Run token/metadata fetches keep working, blocks raw UDP/TCP port 53 egress via firewall, and turns on Cloud DNS query logging (`google_dns_policy`) to log every blocked probe.

## MCP Toolbox `1.18.0` and Cloud Run sidecars (Step 3)

- **`_meta["toolbox/authParam"]` schema stripping:** MCP Toolbox `1.18.0` enforces `authServices`-bound parameters server-side, while still listing the parameter in `/mcp` `tools/list` alongside `_meta["toolbox/authParam"]`. Generic MCP clients such as ADK `McpToolset` do not strip that Toolbox extension automatically; `ToolboxMcpToolset` in `services/agent/mcp_client.py` removes those keys from the model-visible schema.
- **Placeholder password with IAM auth:** Toolbox's `postgres` source validator rejects an empty `password` even when `cloud-sql-proxy --auto-iam-authn` handles authentication; `config/tools.*.yaml` passes a non-empty placeholder string.
- **Sidecar bind address:** Cloud Run TCP startup probes dial the pod IP on `0.0.0.0`, so `cloud-sql-proxy`, `jwks-sidecar`, `mcp-ingress-guard`, and `tokenx-sidecar` bind `0.0.0.0` while local peers connect via `127.0.0.1`.
- **In-VPC verification job (`step3-verify`):** `services/vpc_verify/` packages a minimal Python 3.13 + `httpx` Cloud Run job that executes base64-encoded probes inside `ep01-services-subnet`; `scripts/verify_step.sh` builds and deploys `step3-verify` automatically on first run if absent.

## Cloud SQL `FORCE ROW LEVEL SECURITY` and `SECURITY DEFINER` (Step 4)

- On Cloud SQL PostgreSQL, `postgres` is `cloudsqlsuperuser` (`rolbypassrls = false`), so `FORCE ROW LEVEL SECURITY` on `sales.orders` also applies inside `SECURITY DEFINER` functions owned by `postgres`. `db/postgres/03_rls_and_procs.sql` adds an explicit `refund_proc_owner_isolation` policy for `postgres` and calls `set_config('app.current_user_email', p_owner_email, true)` inside `sales.refund_order`.

## Cross-project Shared VPC internal ingress and Keycloak `26.8.0` (Step 5)

- **Shared VPC `--ingress internal`:** A Cloud Run service in `gov-hub` (`keycloak`) with `--ingress internal` returns `404` to callers in `agent-rt` unless `keycloak` is also attached to the Shared VPC via Direct VPC Egress (`--network ep01-shared-vpc --subnet ep01-services-subnet`).
- **Standard Token Exchange:** Keycloak `26.8.0` supports RFC 8693 Standard Token Exchange out of the box when `orders-agent` is in `Token_in`'s audience. The preview `token-exchange-delegation` feature is disabled in `services/keycloak/Dockerfile`.
- **Lab-only Keycloak settings:** `dev-mem` storage, `KC_HOSTNAME_STRICT=false`, seeded demo accounts in `realm-ep01.json`, and the OAuth `password` grant are **lab-only** shortcuts. Production systems use an external PostgreSQL backend, strict hostnames, Secret Manager for all client secrets, and OIDC Authorization Code + PKCE (or emerging IETF Cross-App Access `ID-JAG` / RFC 7523).

## Two Envoy sidecars and `tokenx-sidecar` in one Cloud Run pod (Step 6)

- **Envoy `--base-id 1`:** Containers in a Cloud Run pod share a network namespace, so running two Envoy processes with the default `--base-id 0` fails with `unable to bind domain socket with base_id=0, errno=98`. `envoy-agent-ingress` passes `--base-id 1`.
- **Upstream TLS verification on Cloud Run wildcard certs:** In Envoy v3 `UpstreamTlsContext`, omitting `validation_context` disables certificate verification. `envoy-agent-egress.yaml.tmpl` configures `trusted_ca: /etc/ssl/certs/ca-certificates.crt` plus `match_typed_subject_alt_names` with `matcher.exact: "__MCP_READ_HOST__"` (Envoy verifies that the exact target hostname safely matches Cloud Run's `*.run.app` wildcard SAN).
- **Out-of-process `tokenx-sidecar` (`ext_proc`):** `envoy-agent-egress` disables `ext_proc` on `deny_all_unregistered` via `ExtProcPerRoute` (`disabled: true`) so unregistered hosts get an immediate `HTTP 403`. For allowlisted MCP hosts, `envoy-agent-egress` streams `REQUEST_HEADERS` only (`request_body_mode: NONE`, `failure_mode_allow: false`) to `tokenx-sidecar:8082`, which owns all `KC_*` Secret Manager bindings, strips `x-subject-token`, and injects host-locked 300s `Token_obo` + Cloud Run IAM `Authorization` on the wire.
- **Two-layer header hygiene:** `envoy-agent-ingress.yaml` strips spoofable headers (`x-user-token`, `x-subject-token`, `x-forwarded-user`, `orders_obo_jwt_token`, `x-tokenx-injected`) before forwarding to `governed-app:8081` and stamps `Content-Security-Policy` (`img-src 'none'`), `X-Content-Type-Options: nosniff`, and `Referrer-Policy: no-referrer` at the proxy edge. Setting `IAP_JWT_AUDIENCE` in `.env` enables full cryptographic verification of `X-Goog-IAP-JWT-Assertion` inside `governed-app`.

## Model Armor Regional Endpoint (`*.rep.googleapis.com`) over PSC (Step 7)

- **Regional HTTPS PSC NEG + Internal ALB:** Model Armor uses a 3-level Regional Endpoint (`modelarmor.<region>.rep.googleapis.com`). The global `all-apis` PSC IP (`10.255.0.10`) serves a `*.googleapis.com` wildcard certificate that fails hostname verification for 3-level `*.rep.googleapis.com`, and Model Armor rejects HTTP ALB frontends (`403 SSL is required`). `infra/terraform/07_screening` exposes it privately (zero NAT, zero default route) via a Regional PSC NEG behind a Regional Internal HTTPS ALB (`10.10.2.60:443`) with its CA certificate mounted from Secret Manager (`MODEL_ARMOR_CA_CERT_PEM`).
- **`sanitizeUserPrompt` for tool outputs:** Model Armor executes `pi_and_jailbreak` on `sanitizeUserPrompt`. `after_tool_callback` unwraps ADK's Pydantic `CallToolResult` and inner JSON and screens each leaf string field (`len >= 16`) individually via `sanitizeUserPrompt` to prevent JSON escaping and multi-field confidence dilution. `normalize_for_screening` decodes Base64 runs of 20+ payload characters (including padded 24-char runs).
- **HTTP 400 vs HTTP 503:** Policy matches (`MATCH_FOUND`) return **HTTP 400** (`blocked_by_model_armor`); API or network failures return **HTTP 503** (`model_armor_unavailable`), failing closed in both cases.

## ADK `2.x` Workflows on Vertex AI (Step 8)

- **Pydantic `ge=0.01` vs `gt=0`:** `google-genai` 2.34's Vertex AI `types.Schema` rejects JSON Schema `exclusiveMinimum` (emitted by `Field(gt=0)`) with `extra_forbidden`. Use `Field(ge=0.01, le=500.0)`.
- **`InMemorySessionService.get_session()` copy semantics:** `get_session()` returns a deep copy, so state changes outside an ADK event `state_delta` do not persist across HTTP requests. `governed-app` passes `state_delta` on `RequestInput` resume and sets `maxScale: "1"` in `service.step8.yaml.tmpl` (production uses Vertex AI Agent Engine Sessions or PostgreSQL/Spanner).
- **Idempotency & dual control:** `idempotency_key` hashes `(verified_caller, order_id, amount_usd, "refund")` so a legitimately different refund amount on the same order gets a distinct key. In this lab, the signed-in learner approves the refund directly; in production, high-value writes require a second reviewer (dual control / RBAC).

## Cloud SQL Data Access audit logs, OTel propagation, and kill switch (Step 9)

- **BigQuery sink IAM propagation:** Allow ~30–60 seconds after `terraform apply` for the sink's `roles/bigquery.dataEditor` binding on `security_telemetry` to propagate before sending test traffic.
- **OpenTelemetry `traceparent` + `BigQueryAgentAnalyticsPlugin`:** `service.{read,write}.step5.yaml.tmpl` pass `--sql-commenter --telemetry-gcp --telemetry-gcp-project=${DATA_PROJECT}` to MCP Toolbox (with `roles/cloudtrace.agent` granted in `03_tool_server/main.tf`), and `service.step9.yaml.tmpl` attaches ADK's `BigQueryAgentAnalyticsPlugin` via `App(plugins=...)` writing directly to `gov-hub.security_telemetry.agent_events`. `db/bigquery/03_chain_of_custody.sql` joins `agent_events` and `cloudaudit_googleapis_com_data_access` on `trace_id`; the stderr timestamp-window query remains available as a fallback when inspecting Cloud Run GFE trace boundaries.
- **Kill switch IAM latency and Terraform ownership:** `scripts/kill_switch.sh` revokes `roles/run.invoker` for `orders-agent-sa` on `data-mcp`. IAM revocation can take 1–2 minutes to propagate globally, and running `terraform apply` in `03_tool_server` restores the binding unless removed there too.
