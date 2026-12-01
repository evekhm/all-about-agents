---
time: 5 min
---

# Break it, then fix it

This is the hands-on chaos lab for [Episode 02: A Mental Model for Designing Agentic Systems](https://evekhm.github.io/all-about-agents/ep02_designing_agentic_systems.html).

You start with a naive self-healing repository worker that accepts unsigned webhooks, inlines raw logs, opens duplicate pull requests, ignores operator halt flags, loses work when a worker crashes, and passes raw build logs directly to a tool-holding model. You run ten chaos scenarios and watch every one succeed. Then you turn on one control at a time across the four Episode 02 blocks — **Boundary**, **Control Plane**, **Workflow**, and **Safeguards** — and watch each failure flip from `EXPLOITED` to `BLOCKED` or `CONTAINED`.

## LLM Modes

- **Built-in simulator (`LLM_MODE=mock`, default):** Zero API keys, zero spend, and deterministic reproduction of every prompt injection, infinite loop, and test-deletion failure.
- **Live Gemini 4 (`LLM_MODE=vertex`, optional):** Set `AGENT_MODEL=gemini-4-hydrogen` with Vertex AI credentials to run the same ADK 2.x workflow against a live model. Security scenarios in live mode are scored on capability reachability as well as observed compliance.

!!! tip "Prefer to let a coding agent drive?"
    Give it [AGENT_RUNBOOK.md](https://github.com/evekhm/all-about-agents/blob/main/ep02_designing_agentic_systems-lab/docs/AGENT_RUNBOOK.md) and follow along here to see what it runs and why.
