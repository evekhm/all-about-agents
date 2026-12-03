# Step 5 · Tiered Model Economics (Episode 03 Q2)

Close **F5a** by running the Q2 three-tier cascade (`src/tier_router.py`) across all 30 benchmark cases `k=3` times (90 total runs):

- **Tier 0 (Label-Free Deterministic Rule Router):** Evaluates structured `db_facts` only (`source_region`, `target_region`, `affiliate_ownership_pct`, `data_class` — zero fixture labels) to resolve clean domestic EEA-to-EEA `NOT_APPLICABLE` cases in `<1 ms` with zero LLM tokens (~26.7% of benchmark volume).
- **Tier 2 (`gemini-4-hydrogen`):** Evaluates standard cross-border and Affiliate clauses using Q4 Table 1 input/cached rates (`$1.50` / `$0.075` per 1M tokens, 95% discount, as of 2026-11-24) plus an illustrative `$6.00` / 1M output assumption, computed directly from captured `LlmResponse.usage_metadata`.
- **Tier 4 (`gemini-4-carbon`):** Runs as a real frontier escalation agent when Tier 2 flags `CONFLICT_ESCALATE` or `FAIL` (charging both the Tier 2 call and the Tier 4 escalation call), and serves as the single-tier frontier baseline using illustrative lab rates (`$5.00` / `$0.25` cached / `$25.00` output per 1M tokens; not printed in Q2/Q4 — Q2 Table 2 cites Gemini 4 Neon at `$3/$15` as a mid-tier reference).

```bash
make scorecard PROFILE=step5
make evals
```

> **Latency & Pricing Caveat:** `tiered_p95_latency_ms` is computed over 90 local mock runs (~4–5 tail samples) and reflects local CPU execution timing rather than remote Vertex AI network/model latency. Mock token counts are simulated estimates priced at Q4 Table 1 global-endpoint list rates (as of 2026-11-24).
