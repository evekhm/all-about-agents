# Episode 03 Domain Agent Capstone — Contract-Compliance Agent

This hands-on lab builds the complete **Contract-Compliance Domain Agent** from Episode 03 Question 05, hardened with the enterprise trust layers from Question 01, tiered model economics from Question 02, and compiled hybrid RAG + prefix caching + PostgreSQL `FORCE ROW LEVEL SECURITY` from Question 04.

## Flagship Scenario (`CR-2026-8841`)

Acme GmbH (`ACME-EU`, jurisdiction `DE`) requests replicating German customer Personal Data to `us-east1` with `scc_addendum_attached = false`.
A naive RAG agent retrieves the general Tier 3 `MSA-2025#6.2` or expired `DE-DPA-2024#3.1` and approves it silently.
The hardened ADK 2.15.1 `Workflow` (`hardened_single_agent_policy_engine`) enforces compiled policy retrieval, authority-tier precedence (`DE-DPA-2026#3.1` Tier 2 overrides `MSA-2025#6.2` Tier 3), verbatim quote verification, PostgreSQL `FORCE ROW LEVEL SECURITY`, and deterministic routing to `PEND_FOR_EVIDENCE`, `HITL`, or `AUDIT_RECORD`.

## Steps

- **Step 0 · Setup & Corpus:** Create the Python 3.13 virtualenv, start PostgreSQL 16 (`FORCE RLS`), and verify the 30-case benchmark and Q5 `#sec-6` snippet sync.
- **Step 1 · Break It (`F1`–`F5b`):** Run the naive baseline scorecard and observe all 7 failures reproduce.
- **Step 2 · Compiled RAG & Q5 Core (`F1`):** Enable compiled whole-section Hybrid RRF retrieval, `<defined_terms>`, 1-hop references, and `merge_by_authority_tier`.
- **Step 3 · Trust Layers (`F2`, `F3`):** Enable `alphanumeric_span_exists` quote verification, `PEND_FOR_EVIDENCE`, and the SHA-256 hash-chained `AdjudicationRecord` ledger.
- **Step 4 · ACL, `FORCE RLS` & Caching (`F4a`, `F4b`):** Enforce query-time ACLs + PostgreSQL `FORCE ROW LEVEL SECURITY` (`eu-ops` blocked from `ACME-M&A-CONFIDENTIAL`) and a `>= 4,096`-token static prompt prefix.
- **Step 5 · Tiered Economics (`F5a`):** Run the Q2 Tier 0 -> Tier 2 -> Tier 4 cascade across 30 cases × `k=3` (90 runs).
- **Step 6 · `pass^3` Evals & Pinning (`F5b`):** Enforce the Q1 Layer F `pass^3 >= 0.90` consistency gate and confirm `--inject-drift` fails CI with exit code 1.
