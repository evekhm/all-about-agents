# Episode 02 Chaos Lab — Agent Runbook

Follow these rules when extending or verifying `ep02_designing_agentic_systems-lab/`:

1. Keep `services/worker/workflow.py` structurally aligned with `#appendix-adk` in `../ep02_designing_agentic_systems.html`. Run `make test-snippet-sync` after any workflow edit.
2. Keep `LLM_MODE=mock` deterministic and zero-credential so CI and offline runs always pass. Document `LLM_MODE=vertex` (`AGENT_MODEL=gemini-4-hydrogen`) as an opt-in mode.
3. Never mount `/var/run/docker.sock` into a worker container; `sandbox-runner` is the sole holder of the Docker socket.
4. After editing any file under `guide/docs/`, run `make guide && make test-guide` so `guide/site/` and `index.html` stay in sync.
5. Record every newly observed gotcha or command output directly in the matching `guide/docs/*.md` page and update `PROGRESS.md`.
