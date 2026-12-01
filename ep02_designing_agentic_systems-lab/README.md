# Episode 02 Chaos Lab — Self-Healing Repo

Hands-on companion to [Episode 02: A Mental Model for Designing Agentic Systems](../ep02_designing_agentic_systems.html).

This lab runs locally on Docker Compose with PostgreSQL, the Google Cloud Pub/Sub emulator, a unified Git/GitHub mock PR server, and a dedicated `--network=none` sandbox runner. It supports both a zero-config built-in simulator (`LLM_MODE=mock`, default) and live Gemini 4 (`LLM_MODE=vertex`, `AGENT_MODEL=gemini-4-hydrogen`).

## Lab guide

Built from one source in [`guide/docs/`](guide/docs/):

- **Docs site (Zensical):** `guide/site/index.html` (or run `make guide-serve`)
- **Single page:** [`index.html`](index.html)
- **Live build & verification tracker:** [PROGRESS.md](PROGRESS.md)
- **Coding agent instructions:** [docs/AGENT_RUNBOOK.md](docs/AGENT_RUNBOOK.md)

## Quickstart (5 minutes, zero cloud account)

```bash
make venv
make test-unit
make test-snippet-sync
make scorecard PROFILE=naive
make scorecard PROFILE=full
make evals
make rollout
```

To run the full local Docker stack (PostgreSQL + Pub/Sub emulator + Intake + Git/PR + Sandbox Runner):

```bash
cp .env.example .env
make up
```
