---
time: 10 min
lab_status: ready
---

# Clean up

Tear down everything in reverse dependency order when you finish, so idle Cloud SQL instances, Keycloak (`--min-instances 1`), PSC endpoints, and the Regional Internal HTTPS ALB stop billing.

## 1. Preview the teardown order

`scripts/cleanup.sh` removes all `gcloud`-created Cloud Run services, jobs, and the Model Armor template **first** (so Shared VPC subnets and PSC endpoints can be deleted cleanly), and then destroys every Terraform module in reverse order (`09_audit_and_perimeter` -> `07_screening` -> `05_identity_exchange` -> `03_tool_server` -> `02_governed_foundation` -> `01_naive_prototype` -> `00_projects`):

```bash
./scripts/cleanup.sh --dry-run
```

## 2. Run the full teardown

```bash
./scripts/cleanup.sh --confirm
```

!!! warning "Shared VPC and org-level leftovers"
    - **Shared VPC host project:** Deleting Cloud Run services and `02_governed_foundation` detaches the service projects before `00_projects` deletes `net-host`. If Terraform reports `net-host` still has attached service projects, wait 60 seconds and re-run `terraform -chdir=infra/terraform/00_projects destroy`.
    - **Optional org-level VPC-SC perimeter:** If you enabled `enable_vpc_sc_dry_run = true` in Step 9, confirm `09_audit_and_perimeter` destroyed `ep01_governed_perimeter` before deleting the projects (an org-level perimeter outlives deleted projects).
    - **30-day recovery window:** Deleted Google Cloud projects stay recoverable for 30 days before permanent deletion.

## What you've done

- Built a vulnerable agent prototype (Step 1) and watched all eight attacks (`T1`–`T8`) succeed deterministically.
- Built a zero-NAT, PSC-only Shared VPC and private Cloud SQL instance (Step 2).
- Replaced raw SQL with parameterized MCP Toolbox tools and IAP-bound caller identity, closing `T1` and `T4` (Step 3).
- Enforced `FORCE ROW LEVEL SECURITY`, restricted views, and stored-procedure writes inside Cloud SQL, closing `T3` and the PII leak (Step 4).
- Added Keycloak RFC 8693 token exchange and fail-closed Envoy `ext_authz` in front of MCP Toolbox, closing `T5` (Step 5).
- Wrapped the agent in ingress/egress Envoy sidecars, strict CSP (`img-src 'none'`), and server-side image stripping, closing `T6` (Step 6).
- Added fail-closed Model Armor and Sensitive Data Protection screening over a private Regional HTTPS PSC endpoint, closing `T2` (Step 7).
- Added an ADK 2.x 3-node HITL approval workflow with deterministic idempotency keys and a zero-tool Quarantine LLM, closing `T7` (Step 8).
- Enabled 400-day Cloud SQL and agent BigQuery audit sinks plus a reversible emergency kill switch, closing `T8` (Step 9).

Read the episode again with the lab in mind: [Episode 01](https://evekhm.github.io/all-about-agents/ep01_securing_agent_to_database.html).
