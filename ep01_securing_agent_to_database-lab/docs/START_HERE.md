# Reading List: Pairing Episode 01 with the Reference Lab

For building and running the lab step by step on Google Cloud (**Steps 0–9**), follow the **[Lab Guide](../guide/docs/index.md)** (live at <https://evekhm.github.io/all-about-agents/ep01_securing_agent_to_database-lab/guide/site/>).

This page is a companion reading list mapping each section of [Episode 01](../../ep01_securing_agent_to_database.html) to the corresponding code, Envoy exercises, and lab step.

## Background & Local Exercises (No Cloud Required)

- **Episode 01 Problem Framing:**
  - [Scenario & Naive Prototype (`#part-01`)](../../ep01_securing_agent_to_database.html#part-01) · [services/agent/naive_agent.py](../services/agent/naive_agent.py) · [attacks/payloads.py](../attacks/payloads.py)
  - [Threats `T1`–`T8` & Nine Defense Layers `L1`–`L9` (`#part-02`)](../../ep01_securing_agent_to_database.html#part-02)
  - [Reference Architecture Hero (`#part-02b`)](../../ep01_securing_agent_to_database.html#part-02b)
- **Local Envoy Proxy Lessons (35 min, Docker Compose):**
  - [02 · Envoy Proxy & Agent Gateway Mechanics](02_ENVOY_AND_AGENT_GATEWAY_MECHANICS.md)
  - [Lesson 1: Basic Proxy (`Listener → Cluster`)](envoy_lessons/lesson1_basic_proxy/README.md)
  - [Lesson 2: Egress Allowlist (`L6` Default-Deny `403`)](envoy_lessons/lesson2_egress_allowlist/README.md)
  - [Lesson 3: `ext_proc` Header Mutation (`L2` / `L5`)](envoy_lessons/lesson3_ext_proc/README.md)
- **Local Python Tests (5 min):**
  ```bash
  python3 -m venv .venv
  .venv/bin/pip install -e ".[dev]"
  .venv/bin/pytest -q tests
  ```

## Episode 01 ↔ Lab Guide Steps 0–9

- **Steps 0–1 (Projects & Vulnerable Prototype):** [guide/docs/step-0.md](../guide/docs/step-0.md), [step-1-deploy.md](../guide/docs/step-1-deploy.md), [step-1-attacks.md](../guide/docs/step-1-attacks.md)
- **Step 2 (Governed Network & PSC-only Cloud SQL):** [Episode Stage 10 (`#part-10`)](../../ep01_securing_agent_to_database.html#part-10) · [guide/docs/step-2.md](../guide/docs/step-2.md)
- **Step 3 (`L4` MCP Toolbox & Out-of-Band Identity):** [Episode Stage 3 (`#part-03`)](../../ep01_securing_agent_to_database.html#part-03) · [guide/docs/step-3.md](../guide/docs/step-3.md)
- **Step 4 (`L7` Database RLS & Stored Procedures):** [Episode Stage 5 (`#part-05`)](../../ep01_securing_agent_to_database.html#part-05) · [guide/docs/step-4.md](../guide/docs/step-4.md)
- **Step 5 (`L5` Keycloak RFC 8693 & Envoy `ext_authz`):** [Episode Stage 6 (`#part-06`)](../../ep01_securing_agent_to_database.html#part-06) · [guide/docs/step-5.md](../guide/docs/step-5.md)
- **Step 6 (`L1`/`L6` Ingress & Egress Envoy + Strict CSP):** [Episode Stages 7–8 (`#part-07`)](../../ep01_securing_agent_to_database.html#part-07) · [guide/docs/step-6.md](../guide/docs/step-6.md)
- **Step 7 (`L2` Fail-Closed Model Armor & SDP):** [Episode Stage 9 (`#part-09`)](../../ep01_securing_agent_to_database.html#part-09) · [guide/docs/step-7.md](../guide/docs/step-7.md)
- **Step 8 (`L3`/`L8` ADK 2.x HITL Workflow & Quarantine):** [Episode Stage 12 (`#part-12`)](../../ep01_securing_agent_to_database.html#part-12) · [guide/docs/step-8.md](../guide/docs/step-8.md)
- **Step 9 (`L9` 400-day Audit Sinks, Kill Switch & VPC-SC):** [Episode Stage 13 (`#part-13`)](../../ep01_securing_agent_to_database.html#part-13) · [guide/docs/step-9.md](../guide/docs/step-9.md)

## Deep-Dive Design Notes & Progress

- [00 · GCP Organization, Folder & Project Setup](00_GCP_ORG_AND_PROJECT_SETUP.md)
- [01 · Gateway-Side Token Injection Spike](01_GATEWAY_INJECTION_SPIKE.md) (Track B `AgentGateway` + `REQUEST_AUTHZ` `AuthzExtension` research)
- [PROGRESS.md](../PROGRESS.md) — Track A (verified live) vs Track B (managed Agent Runtime, planned) status tracker
