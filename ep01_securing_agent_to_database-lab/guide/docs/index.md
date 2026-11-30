---
time: 5 min
---

# Episode 01 lab: Break it, then fix it

This is the hands-on companion to [Episode 01: Securing the Agent-to-Database Connection](https://evekhm.github.io/all-about-agents/ep01_securing_agent_to_database.html).

You build the agent from the episode the way first versions usually get built: it writes its own SQL, connects with one admin password, can call any URL, and renders whatever Markdown it returns. You attack it and watch all eight attacks from the episode succeed. Then, on a separate governed side, you add one control at a time. After each step you rerun the attack that the step is meant to stop, and it changes from "succeeds" to "blocked".

![The lab: the vulnerable prototype on the left, the governed build on the right. Blue numbers show the step that adds each box.](img/architecture.png)

## What you'll build

- **Step 1, the "before":** a vulnerable prototype in its own project. It stays up for the whole lab.
- **Steps 2–9, the "after":** a governed build in four projects. It has a network with no way out to the internet, a tool server that owns the SQL, row security in the database, token exchange, gateways, screening, human approval, and an audit trail with a kill switch.

## What you'll learn

- Why each of the eight threats in the episode (T1–T8) works against a naive agent.
- Which control stops which threat, seen live rather than read about.
- The difference between a deterministic boundary and a probabilistic mitigation, in a running system.

## Your first session

Prerequisites, step 0 and step 1 take about 90 minutes. You finish with a working agent that you have broken eight ways yourself.

!!! tip "Prefer to let a coding agent drive?"

    Give it [AGENT_RUNBOOK.md](https://github.com/evekhm/all-about-agents/blob/main/ep01_securing_agent_to_database-lab/docs/AGENT_RUNBOOK.md) and follow along here to see what it's doing and why.
