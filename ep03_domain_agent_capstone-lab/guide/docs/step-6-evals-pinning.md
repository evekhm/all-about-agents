# Step 6 · `pass^3` Consistency Gate & Model Pinning (Episode 03 Q1 Layer F)

Close **F5b** by running the golden-set `pass^3` evaluator (`evals/pass_k_eval.py`). Unlike `pass@3` (at least 1 of 3 succeeds, used in Episode 02), `pass^3` requires **all 3 runs** on a case to produce the exact expected route and status:

```bash
make scorecard PROFILE=full    # All 7 probes BLOCKED/CONTAINED; exits 1 if any EXPLOITED
make scorecard-matrix          # Full scenario x profile JSON matrix (naive, step2..step5, full)
make evals                     # Pinned model: pass^3 = 1.00 -> exits 0
make evals-drift               # Simulated model-swap drift: pass@3 = 1.00, pass^3 = 0.8333 -> python exits 1 (make reports 2)
```

Notice how `pass@3` stays `1.00` during simulated drift while `pass^3` drops to `0.8333` (`< 0.90`) and fails CI with a non-zero exit code, printing the exact `{case_id, expected, observed_per_run}` diff for each regressed case (`CR-2026-8841` through `CR-2026-8845`).

> **Synthetic Golden-Set Provenance Note:** The 30 compliance cases and contract corpus in this lab are synthetic fixtures built for deterministic local verification. In production, golden eval sets must be curated from real customer tickets and historical adjudication traces — see [Episode 03 · Question 01 (Layer F)](../../../ep03_q1_enterprise_llm_trust.html) for the full production eval methodology.
