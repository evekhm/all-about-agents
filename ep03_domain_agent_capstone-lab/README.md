# Episode 03 Domain Agent Capstone — Contract-Compliance Agent

Hands-on companion lab for [Episode 03 · Question 05 (Domain-Specific Agent)](../ep03_q5_domain_specific_agent.html), integrating [Question 01 (Enterprise LLM Trust)](../ep03_q1_enterprise_llm_trust.html), [Question 02 (Model Spectrum Economics)](../ep03_q2_model_spectrum_economics.html), and [Question 04 (Modern RAG & Caching)](../ep03_q4_modern_rag_pairings.html).

Runs locally with zero cloud setup (`LLM_MODE=mock`, optional `LLM_MODE=vertex` with `gemini-4-hydrogen` + `gemini-4-carbon`) and local PostgreSQL 16 `FORCE ROW LEVEL SECURITY` via Docker Compose.

## Quickstart

```bash
cd ep03_domain_agent_capstone-lab
make venv
make up                             # Starts PostgreSQL 16 with FORCE ROW LEVEL SECURITY on port 5433
make test-unit                      # Unit + live Q5 #sec-6 HTML ADK Workflow snippet-sync tests
make test-rls                       # Live PostgreSQL FORCE RLS + audit chain integration tests
make scorecard PROFILE=naive        # All 7 probes EXPLOITED
make scorecard PROFILE=step2        # Cumulative step profiles: step2, step3, step4, step5, step6/full
USE_POSTGRES=1 make scorecard PROFILE=full  # All 7 probes BLOCKED/CONTAINED against live Postgres (exits 1 on regression)
make scorecard-matrix               # Full scenario x profile JSON matrix
make evals                          # 30 cases x k=3 = 90 runs (pass^3 gate + Q2 tiered cost)
make evals-drift                    # Simulated model-swap drift (python exits 1; make reports 2)
make guide                          # Builds Zensical multi-page site + single-page index.html
make test-guide
make down                           # Stops and removes Postgres container/volume
```

## Optional Live Vertex AI Mode (`LLM_MODE=vertex`)

```bash
export GOOGLE_GENAI_USE_VERTEXAI=TRUE
export GOOGLE_CLOUD_PROJECT="<your-gcp-project>"
export GOOGLE_CLOUD_LOCATION="global"
export AGENT_MODEL="gemini-4-hydrogen"
export AGENT_MODEL_TIER4="gemini-4-carbon"
make scorecard-vertex PROFILE=full
```

Note: Live Vertex AI calls bill your Google Cloud project. In `LLM_MODE=vertex`, F5b's drift simulation is marked `mock_only` and F2's fabricated quote is injected via `after_model_callback`.

## Architecture

- **ADK 2.15.1 Workflow (`src/workflow.py`):** Exact Q5 `#sec-6` graph (`ingress_and_guard` -> `single_policy_agent` -> `verify_using_code` -> `write_audit_decision_record` / `request_missing_evidence` / `escalate_to_hitl`) reading `skills/policy_review/SKILL.md`, with `ThinkingConfig(thinking_level="LOW")` and mode-agnostic prefix-hash / `usage_metadata` callbacks.
- **Compiled Policy RAG (`src/compiler.py`):** RLS-gated candidate hydration, whole-section Hybrid BM25 + dense RRF, effective-date + jurisdiction scope filter, 1-hop cross-reference loader, `<defined_terms>` injection, word-boundary per-section `alphanumeric_span_exists`, and `merge_by_authority_tier` (`Statute(1) > DPA/SOW(2) > MSA(3)`).
- **PostgreSQL `FORCE RLS` (`src/db/schema.sql`, `src/db/store.py`):** Non-superuser `app_reader` (`NOBYPASSRLS`) enforcing tenant and role ACLs across `case_records`, `policy_sections`, and `adjudication_records`, plus a serialized `SECURITY DEFINER` append-only SHA-256 hash chain.
- **Tiered Economics & `pass^3` Evals (`src/tier_router.py`, `evals/`):** Label-free Tier 0 -> Tier 2 (`gemini-4-hydrogen`) -> real Tier 4 (`gemini-4-carbon`) cascade priced from `usage_metadata` at Q4 Table 1 rates (as of 2026-11-24), plus a 30-case × `k=3` `pass^3` consistency gate.

> **Synthetic Golden-Set Provenance Note:** All 30 compliance cases and contract documents are synthetic fixtures for deterministic local verification. Production golden sets must come from real customer and adjudication traces (see [Episode 03 · Question 01](../ep03_q1_enterprise_llm_trust.html)).
