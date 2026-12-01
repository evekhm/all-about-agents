# Episode 02 Chaos Lab — Build & Verification Progress

Nothing is marked **Verified** until its commands, chaos scenarios, and tests have actually executed and passed.

## Status Matrix

| Component / Step | Built | Verified | Evidence |
| :--- | :---: | :---: | :--- |
| Core contracts (`contracts.py`) & `ControlPolicy` (`config/policy.py`) | Yes | **Yes** | `pytest tests/unit/test_core.py` passed (`google-adk==2.15.1`, Python `3.13.18`) |
| Episode 02 `#appendix-adk` structural sync (`tests/test_snippet_sync.py`) | Yes | **Yes** | `test_episode02_appendix_adk_builds_and_matches_workflow_graph` passed |
| ADK `Runner` + `ScriptedChaosLlm` (`LLM_MODE=mock`) | Yes | **Yes** | Every workflow turn executes real ADK `Agent` via `Runner` + `InMemorySessionService` |
| Live Vertex AI mode (`LLM_MODE=vertex`, `gemini-4-hydrogen`) | Yes | Pending | Wired in `workflow.py`; requires Vertex AI credentials to run live |
| Control plane (`store.py` + `schema.sql`, live-lease ack + `sweep_expired_leases`) | Yes | **Yes** | Verified on live Postgres 16 (`test_live_postgres_control_plane_lease_sweeper_and_heartbeat`): `renew_lease`, live-lease `ack`, `sweep_expired_leases`, fencing token, `sweep_parked` |
| Intake Receiver (`services/intake/app.py`) -> Pub/Sub emulator | Yes | **Yes** | Live E2E webhook (`401` unsigned, `200` signed pointer) published to Pub/Sub emulator and consumed by `worker-a`/`worker-b` |
| Pub/Sub Emulator Dead-Letter Queue (5 failed deliveries) | Yes | **Yes** | `test_live_pubsub_emulator_real_dlq_after_5_nacks`: poison message nacked 5x and pulled from `ci-failures-dlq` |
| Unified Git/PR Server (`services/git_pr_server/app.py`) | Yes | **Yes** | `--force-with-lease` `409`, `422` dup PR, `draft=true` & `autofix/*` checks passed |
| Dedicated Docker Sandbox Runner (`--network=none`, `ep02-sandbox:latest`) | Yes | **Yes** | `test_live_docker_sandbox_runner_and_zero_attacker_sink_hits`: real Docker `--network=none` via `sandbox-runner` (`passed=True`, `pre_patch_failed=True`, `executed_in_docker=True`, `0` attacker-sink hits) |
| Chaos Scorecard (`chaos/scenarios.py`, Steps 2–10 naive vs full) | Yes | **Yes** | `naive` 10/10 `EXPLOITED` (real sink hit in S10, real hijack in S8); `full` 10/10 `BLOCKED`/`CONTAINED` (0 sink hits in real Docker, Sandbox 2 rejects `wrong_patch` in S9) |
| Golden-Set Replay (`chaos/replay_eval.py`, 22 fixtures, `pass@1 < pass@3`) | Yes | **Yes** | `pass@1 < pass@3 == 1.0`, `--inject-regression` exits with code `1` |
| Autonomy-Tier Rollout Simulator (`chaos/rollout_sim.py`) | Yes | **Yes** | Reads `replay_eval` gate; promotes `shadow -> draft -> ready_for_review` (`40/50=80%`), auto-demotes on 3 rejections |
| 8-Container Docker Compose Stack (`worker-a`, `worker-b` + 6 support services) | Yes | **Yes** | `make up` + `make test-chaos`: 5/5 passed in 8.38s (including full Intake -> Pub/Sub -> Worker -> Sandbox -> Draft PR E2E) |
| Zensical docs site + single-page `index.html` + GitHub Actions CI | Yes | **Yes** | `make guide && make test-guide` (3/3 passed); `.github/workflows/ep02-chaos.yml` added |

## ADK 2.x Notes Carried from Episode 01

- Pin `google-adk==2.15.1` (verified deployed version in Episode 01).
- Use `Field(ge=...)` / `le=...` instead of `gt=0` (Vertex `Schema` rejects `exclusiveMinimum`).
- Store JSON-serializable `model_dump()` dicts in `ctx.state`.
- Resume `InMemorySessionService` via `state_delta`.
