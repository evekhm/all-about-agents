# Step 1 · Break It (Naive Baseline `F1`–`F5b`)

Run the scorecard with `PROFILE=naive` to watch all 7 enterprise failure modes reproduce deterministically through the live ADK `Runner`:

```bash
make scorecard PROFILE=naive
```

Observed naive failures:
- **F1:** Fixed chunking severs `"Notwithstanding MSA Section 6.2"`, returns expired `DE-DPA-2024`, omits `<defined_terms>`, and ignores missing schedules and equal-tier contradictions.
- **F2:** A fabricated quote passes unchecked because `alphanumeric_span_exists` is disabled.
- **F3:** Missing SCC evidence on `CR-2026-8841` is silently approved with no immutable `AdjudicationRecord`.
- **F4a:** An `eu-ops` user retrieves `ACME-M&A-CONFIDENTIAL` because ACL and `FORCE RLS` filters are off.
- **F4b:** A per-request UTC timestamp at line 1 of the system prompt yields `0%` prefix cache reuse.
- **F5a:** Every request hits a Tier 4 frontier model with high cost per resolved task.
- **F5b:** An unpinned model alias drifts across `k=3` runs, dropping `pass^3` below the consistency threshold.
