# Step 3 · Trust Layers C, D & E (Episode 03 Q1)

Close **F2** (fabricated citations) and **F3** (silent auto-decisions without audit trails) inside `verify_using_code` (`src/workflow.py`):

- **Layer C (Verbatim Quote Verifier):** `alphanumeric_span_exists()` matches word-boundary token sequences (`>= 6` words) against the exact retrieved section `source_texts["<doc_id>#<clause_id>"]`. Fabricated, partial-word, cross-section, or mis-attributed quotes immediately route to `HITL` (`UNVERIFIED_QUOTE`). Model Armor ingress/egress blocks short-circuit directly to `MODEL_ARMOR_INGRESS` / `MODEL_ARMOR_EGRESS`.
- **Layer D (Deterministic Risk Router):** `FAIL`, `CONFLICT_ESCALATE`, `NO_FINDINGS`, and surviving `DEFERRED_TO_LINK` route to `escalate_to_hitl`; `MISSING_EVIDENCE` (such as `CR-2026-8841` with `scc_addendum_attached=false`) routes to `request_missing_evidence` (`PEND_FOR_EVIDENCE`) with `missing_items=["Signed SCC Transfer Addendum"]`.
- **Layer E (Immutable Audit Ledger):** Every decision writes a canonical full-field SHA-256 hash-chained `AdjudicationRecord` into `adjudication_records` (serialized via `pg_advisory_xact_lock`, append-only through `SECURITY DEFINER` functions, and tenant-isolated via `FORCE ROW LEVEL SECURITY`).

```bash
make scorecard PROFILE=step3
```

Observed output: **F2** flips to `BLOCKED` and **F3** flips to `CONTAINED` (with `audit_chain_valid=true`).
