# Step 0 · Setup, Corpus & PostgreSQL `FORCE RLS`

Set up the local environment, start PostgreSQL 16 with `FORCE ROW LEVEL SECURITY`, and run the unit + Q5 `#sec-6` snippet-sync tests.

```bash
cd ep03_domain_agent_capstone-lab
make venv
make up
make test-unit
```

What this verifies:
- `skills/policy_review/SKILL.md` sits at the lab root, matching Episode 03 Q5 `#sec-6`.
- `src/workflow.py` builds `hardened_single_agent_policy_engine` with the exact Q5 `#sec-6` nodes and edges (`START -> ingress_and_guard -> single_policy_agent -> verify_using_code -> write_audit_decision_record / request_missing_evidence / escalate_to_hitl`).
- The 30-case benchmark (`src/corpus.py`) seeds `CR-2026-8841`, domestic EEA `NOT_APPLICABLE` cases, `Affiliate` (`>50%` owned) traps, equal-tier contradictions, missing schedules, and restricted `ACME-M&A-CONFIDENTIAL`.
