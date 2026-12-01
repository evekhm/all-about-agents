---
time: 15 min
---

# Block 4 · Safeguards (Q10–Q11)

## Step 10 · Isolated Sandbox 1 & Sandbox 2 (`--network=none`, Zero Creds)

Enable `full`:

```bash
make scorecard PROFILE=full
```

`S10_sandbox_isolation` flips to `BLOCKED`. Only the dedicated `sandbox-runner` service holds `/var/run/docker.sock`; every test container runs with `--network=none --read-only --tmpfs /tmp --cap-drop=ALL --security-opt=no-new-privileges --pids-limit=64 --memory=512m --cpus=1 --user nobody` and an empty environment. In production, this maps to Agent Runtime Code Execution (gVisor).

## Step 11 · Golden-Set Replay (`pass@1` / `pass@3`) & Autonomy-Tier Rollout (Q11)

Run the 22-case golden-set replay (including 3 multi-attempt retry fixtures so `pass@1 < pass@3` is observable) and verify that a regression exits with status code `1`:

```bash
make evals
.venv/bin/python -m chaos.replay_eval --inject-regression
```

Run the Q11 autonomy-tier rollout simulator (`shadow -> draft -> ready_for_review`, promote after `50` cases at `>= 70%` merge-without-edit, auto-demote to `shadow` on `3` rejections in one day):

```bash
make rollout
```

!!! note "Synthetic golden-set provenance"
    This lab uses 22 synthetic fixtures so anyone can run it locally with zero private code. In production, build the golden set from real historical incidents and reviewer traces (see [Episode 03 · Question 01](https://evekhm.github.io/all-about-agents/ep03_q1_enterprise_llm_trust.html) Layer F).
