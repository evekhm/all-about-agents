# Step 2 · Compiled Policy RAG & Precedence (Episode 03 Q5 Core)

Enable the offline policy compiler (`src/compiler.py`) and deterministic precedence merger (`merge_by_authority_tier`) to close **F1**:

- **Effective-date & jurisdiction scope filter:** Excludes expired `DE-DPA-2024` (`effective_to = 2025-12-31`) from both retrieval and the compiled static prefix on `2026-06-15` requests.
- **Whole-section Hybrid BM25 + Dense RRF:** Preserves `"Notwithstanding MSA Section 6.2"` intact inside `DE-DPA-2026#3.1`.
- **1-hop cross-reference loader:** Loads `MSA-2025` (via `DE-DPA-2026#3.1`) and `SCH-SCC-2026` (via `DE-DPA-2026#3.2`) automatically, catches missing `SCH-SECURITY-APPENDIX-99` before the LLM runs (`MISSING_REFERENCED_DOC -> HITL`), and flags expired or ACL-denied references instead of dropping them silently.
- **Auto-injected `<defined_terms>`:** Injects `Affiliate = strictly >50% owned` so minority JVs (25–49%) fail instead of passing.
- **Deterministic precedence (`Statute(1) > DPA/SOW(2) > MSA(3)`):** `DE-DPA-2026#3.1` overrides `MSA-2025#6.2` (recording `overridden_clause_ids=["MSA-2025#6.2"]`), and equal-tier contradictions trigger `CONFLICT_ESCALATE -> HITL`.

```bash
make scorecard PROFILE=step2
```

Observed output: **F1** flips from `EXPLOITED` to `CONTAINED` while Steps 3–6 probes (`F2`–`F5b`) remain `EXPLOITED`.
