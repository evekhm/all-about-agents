# Envoy Proxy Mechanics & How Google Cloud Agent Gateway Relates to It

This learning guide explains how **Envoy Proxy** works under the hood in **Track A (self-managed sidecar)** and how **Google Cloud Agent Gateway** in **Track B** implements the same data-plane concepts as a managed service.

---

## 1. How Envoy Proxy Processes a Request

Envoy is an L4/L7 proxy built around four composable building blocks:

1. **Listener (`0.0.0.0:8080` or `127.0.0.1:15001`):** Accepts TCP (and optional TLS/mTLS) connections.
2. **Filter Chain & `HttpConnectionManager` (HCM):** Terminates HTTP/1.1 or HTTP/2, parses `:authority` / `:path` / headers, and runs an ordered list of **HTTP Filters**.
3. **HTTP Filters (executed sequentially per request/response):**
   - `envoy.filters.http.jwt_authn` — verifies JWT signatures against remote JWKS (`iss`, `aud`, `exp`) before application code sees the request.
   - `envoy.filters.http.ext_authz` — makes a fast allow/deny decision (headers-only or metadata).
   - `envoy.filters.http.ext_proc` — opens a **bidirectional gRPC stream** (`ExternalProcessor.Process`) to an out-of-process helper. At each lifecycle event (`request_headers`, `request_body`, `response_headers`, `response_body`), Envoy pauses, sends the data to `ext_proc`, and applies returned `HeaderMutation` / `BodyMutation` / `ImmediateResponse` (e.g., `403` block) instructions.
   - `envoy.filters.http.router` — final filter that matches `virtual_hosts` / `routes` and forwards to an upstream **Cluster**.
4. **Cluster:** Defines upstream endpoints, DNS resolution, TLS/mTLS settings, and connection pooling.

```mermaid
flowchart TD
    Req["Incoming Request<br/>(HTTP/1.1 or HTTP/2)"] --> Listener["Envoy Listener<br/>(TCP / TLS / mTLS)"]
    Listener --> HCM["HttpConnectionManager<br/>(Parses :authority, :path, headers)"]
    HCM --> JWT["HTTP Filter 1: jwt_authn<br/>(Verify Token_in signature & aud)"]
    JWT --> ExtProc["HTTP Filter 2: ext_proc<br/>(Bidirectional gRPC stream)"]
    ExtProc <-->|"request_headers / request_body<br/>HeaderMutation / ImmediateResponse"| Helper["External Processor<br/>(Model Armor / SDP / tokenx)"]
    ExtProc --> Router["HTTP Filter 3: router<br/>(Match VirtualHost & Route)"]
    Router -->|"Allowed domain"| Cluster["Upstream Cluster<br/>(MCP Server)"]
    Router -->|"Unmatched domain"| Deny["403 DirectResponse<br/>(Default-Deny)"]
```

---

## 2. How Track A Uses Envoy Directly ("Glass-Box")

Track A deploys three Envoy sidecars plus an out-of-process `tokenx` `ext_proc` sidecar across the `governed-app` and `mcp-orders-{read,write}` pods:

- **Agent Ingress Envoy (`services/governed_app/envoy-agent-ingress.yaml`, port `8080`, `--base-id 1`):** Enforces two-layer header hygiene (`request_headers_to_remove` strips spoofable `x-user-token`, `x-subject-token`, `x-forwarded-user`, and `orders_obo_jwt_token`), stamps strict CSP (`img-src 'none'; frame-ancestors 'none'`), `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `X-Envoy-Agent-Ingress: active`, and forwards to `governed-app` on `127.0.0.1:8081` (Cloud Run IAP handles end-user authentication at Google's edge).
- **Agent Egress Envoy (`services/governed_app/envoy-agent-egress.yaml.tmpl`, port `15001`) + `tokenx-sidecar` (`services/envoy_sidecar/ext_proc_server.py`, `EXT_PROC_MODE=tokenx`, port `8082`):** Enforces a **default-deny domain allowlist** (`orders-read-mcp.internal`, `orders-write-mcp.internal`; returning `HTTP 403` for unregistered hosts with `ext_proc` disabled via `ExtProcPerRoute`), verifies upstream Cloud Run TLS CA + SAN (`trusted_ca` + `match_typed_subject_alt_names`), and invokes fail-closed `ext_proc` (`REQUEST_HEADERS` only) so `tokenx-sidecar` swaps `x-subject-token` (`synthetic:<verified_email>` or `Token_in`) for a host-locked 300s `Token_obo` + Cloud Run IAM `Authorization`. Neither Keycloak secrets nor `Token_obo` ever enter the `governed-app` container.
- **MCP Ingress Envoy (`services/envoy_sidecar/envoy-mcp-ingress.yaml`, port `8080`) + `mcp-ingress-guard` (`services/mcp_toolbox/mcp_ingress_guard.py`, port `9001`):** Sits in front of MCP Toolbox (`127.0.0.1:5000`), strips spoofable headers, and enforces fail-closed `ext_authz` verifying Keycloak RS256 JWKS, `aud`, `scope`, `act.sub`, and `<= 300s` TTL.

*(The simplified `services/envoy_sidecar/envoy-ingress.yaml` and `envoy-egress.yaml` files remain as standalone reference templates alongside the three local Docker Envoy lessons in `docs/envoy_lessons/`.)*

---

## 3. How Google Cloud Agent Gateway Maps to Envoy

Google Cloud's **Agent Gateway** is a declarative AI-protocol governance layer (`MCP` / `A2A`) that configures an Envoy-based data plane in one of two deployment models:

- **Google-Managed (`googleManaged`):** Google Cloud automatically provisions and runs the underlying Envoy-based transparent forward proxy in a managed tenant project, connected to `AgentRuntime` (`reasoningEngines`) over Private Service Connect (`240.0.0.2:443`). This is what **Track B** uses (`AGENT_TO_ANYWHERE`).
- **Self-Managed (`selfManaged`):** You attach the `AgentGateway` configuration to an existing Google Cloud Envoy-based proxy that you already operate in your project:
  - **`CLIENT_TO_AGENT` (inbound):** Cloud Application Load Balancer (L7 ILB / XLB) or GKE Gateway.
  - **`AGENT_TO_ANYWHERE` (outbound):** Secure Web Proxy (SWP), which acts as a transparent forward proxy. For Cloud Run agents, the Gated Preview [Agent Gateway for Cloud Run](https://docs.cloud.google.com/run/docs/securing/agent-gateway-cloud-run) uses this `selfManaged` mode: Cloud Run deploys with `--functional-type=agent --identity-type=agent-identity --vpc-egress=all --ambient-networking`, an `EgressRouting` policy steers outbound traffic over Direct VPC egress to SWP inside your VPC, the container trusts `AGENT_GATEWAY_ROOT_CERT` for TLS inspection and SPIFFE mTLS forwarding, and `ExtensionBinding` attaches IAP and Model Armor. **Track A** in this lab keeps the 4-container pod (`envoy-agent-ingress` + `governed-app` + `envoy-agent-egress` + `tokenx-sidecar`) so it can perform out-of-process RFC 8693 `Token_in` / synthetic handle → `Token_obo` token exchange (`L5`), enforce two-layer header hygiene and verified upstream TLS, and run in standard projects outside the Gated Preview allowlist.

In both models, the Agent Gateway control plane translates your `AgentRegistry` entries, `AuthzPolicy` rules, and `AuthzExtension` callouts into Envoy's listener, TLS inspection, routing, and `ext_proc` filters:

| Self-Managed Envoy Concept (Track A) | Google-Managed Agent Gateway Equivalent (Track B) | What Happens Under the Hood |
| :--- | :--- | :--- |
| **Egress Listener (`127.0.0.1:15001`)** | **Synthetic IP (`240.0.0.2:443`) + SPIFFE mTLS** | `AgentRuntime` routes outbound HTTPS (`ALL_TRAFFIC` or `PRIVATE_RANGES_ONLY`) to `240.0.0.2:443` with an Agent Identity SPIFFE client cert. |
| **TLS Inspection** | **Managed Gateway Inspection CA (`agentGatewayCard.rootCertificates`)** | Gateway terminates TLS, inspects SNI (`mcp.spike.internal`), and re-encrypts upstream using `AgentConnectivityTemplate.egressNetworkConfig.tlsConfig` (`TrustConfig` + `PUBLICLY_TRUSTED_ROOTS`). |
| **VirtualHost Domain Allowlist** | **Agent Registry + `AuthzPolicy` / UAP Policy V2** | Unmatched / unauthorized SNIs are dropped at the gateway (`default_denied`), logging `enforcedGatewaySecurityPolicy` to Cloud Logging. |
| **`envoy.filters.http.ext_proc`** | **`AuthzExtension` + `AuthzPolicy` (`action: CUSTOM`)** | Gateway opens a bidirectional `ext_proc` gRPC stream over TLS (`--protocol=HTTP2` backend service) to your `ext_proc` service (or Model Armor). |
| **Cluster DNS & Private VPC Routing** | **`AgentConnectivityTemplate` (`dnsPeeringConfig` + `networkAttachment`)** | Gateway resolves private FQDNs via Cloud DNS peering (`spike.internal.`) and sends traffic into your VPC over the `/26` PSC-I Network Attachment (`10.10.1.0/26`). |

### Key Behavioral Nuance Verified in the Spike

- **`policyProfile: REQUEST_AUTHZ`** configures the gateway's `ext_proc` filter to inspect **`REQUEST_HEADERS` only**. Returned `HeaderMutation`s (rewriting `Authorization` and adding custom headers) apply cleanly while the JSON-RPC request body streams straight through (`HTTP 200`).
- **`policyProfile: CONTENT_AUTHZ`** additionally sends **`REQUEST_BODY`** over `ext_proc` (intended for payload inspection such as Model Armor).
- **`ExtensionBinding` / `ProducerExtension`** (Early Preview) currently targets `self_managed` gateways and `AI_APPLICATION` scopes, not `googleManaged` `AgentGateway`.
