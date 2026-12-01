---
time: 5 min
---

# Break it, then fix it

This is the hands-on companion to [Episode 01: Securing the Agent-to-Database Connection](https://evekhm.github.io/all-about-agents/ep01_securing_agent_to_database.html) ([← All About Agents Home](https://evekhm.github.io/all-about-agents/)).

You build the agent from the episode the way first versions usually get built: it writes its own SQL, connects with one admin password, can call any URL, and renders whatever Markdown it returns. You run it in deterministic `MODEL=hijacked` mode so all eight attacks from the episode succeed reliably (and you can also try a live Gemini model). Then, on a separate governed side, you add one control at a time. After each step you rerun the attack that the step is meant to stop, and watch it flip from "succeeds" to "blocked".

![The lab: the vulnerable prototype on the left, the governed build on the right. Blue numbers show the step that adds each box.](img/architecture.png)

## Time, cost, and prerequisites up front

- **Total time:** about **5 hours** end to end (not counting Docker/Cloud Build waits). Prerequisites, Step 0, and Step 1 take about 90 minutes.
- **Idle billing warning:** Several resources bill hourly even when idle: two Cloud SQL instances (`ep01-naive-pg` and `ep01-orders-pg`), `keycloak` (`--min-instances 1`), the Regional Internal HTTPS Load Balancer for Model Armor (`10.10.2.60`), and Private Service Connect endpoints. Run `./scripts/cleanup.sh --confirm` (see [Clean up](clean-up.md)) when finished so you do not accrue surprise charges.
- **Organization-level roles:** Building the full 5-project architecture requires folder/billing roles (`Project Creator`, `Billing Account User`, `Compute Shared VPC Admin`) and optional org roles (`Access Context Manager Admin` for Step 9's optional VPC-SC dry-run perimeter). If you do not have org access, you can still run the local Python test suite (`pytest -q tests`) and the three local Docker [Envoy lessons](https://github.com/evekhm/all-about-agents/blob/main/ep01_securing_agent_to_database-lab/docs/envoy_lessons/README.md) with zero cloud resources.
- **Tracks:** This guide walks through **Track A** (Cloud Run + self-managed Envoy sidecars + Keycloak + Model Armor + ADK 2.x). **Track B** (managed Agent Runtime + Agent Gateway) is tracked separately in [PROGRESS.md](https://github.com/evekhm/all-about-agents/blob/main/ep01_securing_agent_to_database-lab/PROGRESS.md).

## What you'll build

- **Step 1, the "before":** a vulnerable prototype in its own project. It stays up for the whole lab.
- **Steps 2–9, the "after":** a governed build in four projects. It has a network with no way out to the internet, a tool server that owns the SQL, row security in the database, IAP-bound caller identity, token exchange, gateways, screening, human approval, and an audit trail with a kill switch.

## What you'll learn

- Why each of the eight threats in the episode (T1–T8) works against a naive agent.
- Which control stops which threat, seen live rather than read about.
- The difference between a deterministic boundary and a probabilistic mitigation, in a running system.

!!! tip "Prefer to let a coding agent drive?"

    Give it [AGENT_RUNBOOK.md](https://github.com/evekhm/all-about-agents/blob/main/ep01_securing_agent_to_database-lab/docs/AGENT_RUNBOOK.md) and follow along here to see what it's doing and why.
