# Episode 01 Reference Lab — Securing the Agent-to-Database Connection

Companion runnable lab for [Episode 01](../ep01_securing_agent_to_database.html).

## Start here: the lab guide (Steps 0–9)

Follow the **[Episode 01 Lab Guide](https://evekhm.github.io/all-about-agents/ep01_securing_agent_to_database-lab/guide/site/)** (Zensical docs site with sidebar & search) — or open the **[Single-page Guide](https://evekhm.github.io/all-about-agents/ep01_securing_agent_to_database-lab/)** (same source `guide/docs/*.md`, with interactive diagram and progress checkboxes).

- **Reading List & Code Map:** [docs/START_HERE.md](docs/START_HERE.md)
- **Architecture & Roadmap:** [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)
- **Live Build & Verification Tracker:** [PROGRESS.md](PROGRESS.md)

To edit the guide, update `guide/docs/*.md` and run `make guide`.

![Lab architecture: the vulnerable prototype on the left, the governed build on the right](guide/docs/img/architecture.png)

## Local verification (no cloud resources required, 5 min)

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -q tests
```

Optional local Docker exercises: see the three [Envoy Docker Lessons](docs/envoy_lessons/README.md) (`Listener → Cluster`, `L6 Egress Default-Deny`, and `L2 / L5 ext_proc Header Mutation`).

## Reading Map: Episode 01 ↔ Lab Steps & Code

| Episode 01 Stage | Lab Step | Defense Layer | Lab Files & Exercises |
| :--- | :--- | :--- | :--- |
| [Stage 3 · Tool Boundary](../ep01_securing_agent_to_database.html#part-03) | Step 3 | `L4` | [config/tools.read.yaml](config/tools.read.yaml), [config/tools.write.yaml](config/tools.write.yaml), [services/agent/mcp_client.py](services/agent/mcp_client.py) |
| [Stage 5 · Database RLS & CLS](../ep01_securing_agent_to_database.html#part-05) | Step 4 | `L7` | [db/postgres/01..03.sql](db/postgres/03_rls_and_procs.sql), [db/bigquery/01..02.sql](db/bigquery/02_row_access_policy.sql) |
| [Stage 6 · mTLS, DPoP & Token Exchange](../ep01_securing_agent_to_database.html#part-06) | Step 5 | `L5` | [services/envoy_sidecar/tokenx_service.py](services/envoy_sidecar/tokenx_service.py), [services/keycloak/](services/keycloak/Dockerfile), [Envoy Lesson 3](docs/envoy_lessons/lesson3_ext_proc/README.md) |
| [Stage 7–8 · Envoy Ingress, Egress & CSP](../ep01_securing_agent_to_database.html#part-07) | Step 6 | `L1` `L6` | [services/governed_app/envoy-agent-egress.yaml.tmpl](services/governed_app/envoy-agent-egress.yaml.tmpl), [Envoy Lesson 1](docs/envoy_lessons/lesson1_basic_proxy/README.md), [Envoy Lesson 2](docs/envoy_lessons/lesson2_egress_allowlist/README.md) |
| [Stage 9 · Model Armor & Normalization](../ep01_securing_agent_to_database.html#part-09) | Step 7 | `L2` | [services/agent/callbacks.py](services/agent/callbacks.py), [infra/terraform/07_screening/](infra/terraform/07_screening/main.tf) |
| [Stage 10–11 · PSC & VPC-SC](../ep01_securing_agent_to_database.html#part-10) | Steps 2 & 9 | `L6` | [infra/terraform/02_governed_foundation/](infra/terraform/02_governed_foundation/network.tf), [infra/terraform/09_audit_and_perimeter/](infra/terraform/09_audit_and_perimeter/vpc_sc.tf) |
| [Stage 12 · Workflows, HITL & Quarantine](../ep01_securing_agent_to_database.html#part-12) | Step 8 | `L3` `L8` | [services/agent/workflow.py](services/agent/workflow.py), [services/agent/quarantine.py](services/agent/quarantine.py) |
| [Stage 13 · Audit & Kill Switch](../ep01_securing_agent_to_database.html#part-13) | Step 9 | `L9` | [db/bigquery/03_chain_of_custody.sql](db/bigquery/03_chain_of_custody.sql), [scripts/kill_switch.sh](scripts/kill_switch.sh) |
