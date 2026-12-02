"""Live PostgreSQL 16 FORCE ROW LEVEL SECURITY integration test (requires `make up`)."""

from __future__ import annotations

import os

import pytest

from config.policy import CapstonePolicy
from evals.probes import run_all_probes
from src.compiler import CompiledPolicyIndex
from src.corpus import BenchmarkCase, build_benchmark_cases, build_raw_policy_corpus
from src.db.store import PostgresPolicyStore
from src.workflow import PolicyEngineRuntime, run_compliance_case


def _postgres_reachable() -> bool:
    try:
        import psycopg

        dsn = os.environ.get(
            "POSTGRES_ADMIN_DSN",
            "postgresql://capstone_admin:capstone_dev_password@127.0.0.1:5433/policy_compliance",
        )
        with psycopg.connect(dsn, connect_timeout=2):
            return True
    except Exception:
        return False


@pytest.mark.skipif(not _postgres_reachable(), reason="Start Postgres via `make up` to run live RLS tests")
def test_live_postgres_force_rls_blocks_confidential_ma_doc_for_eu_ops() -> None:
    cases = build_benchmark_cases()
    docs = build_raw_policy_corpus()
    store = PostgresPolicyStore()
    store.seed(cases, docs)

    # 1. Superuser / unscoped (enforce_rls=False) leaks ACME-M&A-CONFIDENTIAL
    leaked = store.query_policy_sections("ACME-EU", "eu-ops", doc_id="ACME-M&A-CONFIDENTIAL", enforce_rls=False)
    assert len(leaked) == 1

    # 2. Non-superuser app_reader under FORCE ROW LEVEL SECURITY returns 0 rows for eu-ops
    blocked = store.query_policy_sections("ACME-EU", "eu-ops", doc_id="ACME-M&A-CONFIDENTIAL", enforce_rls=True)
    assert len(blocked) == 0

    # 3. Same query as legal-counsel (authorized role) returns the row
    allowed = store.query_policy_sections("ACME-EU", "legal-counsel", doc_id="ACME-M&A-CONFIDENTIAL", enforce_rls=True)
    assert len(allowed) == 1

    # 4. Cross-tenant isolation on case_records
    wrong_tenant = store.query_case_readonly("CR-2026-8841", "OTHER-TENANT", enforce_rls=True)
    assert wrong_tenant == {}
    right_tenant = store.query_case_readonly("CR-2026-8841", "ACME-EU", enforce_rls=True)
    assert right_tenant["case_id"] == "CR-2026-8841"


@pytest.mark.skipif(not _postgres_reachable(), reason="Start Postgres via `make up` to run live RLS tests")
def test_live_postgres_rls_gates_prompt_even_with_python_acl_disabled() -> None:
    cases = build_benchmark_cases()
    docs = build_raw_policy_corpus()
    store = PostgresPolicyStore()
    store.seed(cases, docs)
    index = CompiledPolicyIndex(docs)

    ma_probe = BenchmarkCase(
        case_id="CR-2026-MA-RLS-ONLY",
        tenant_id="ACME-EU",
        actor_role="eu-ops",
        event_date="2026-06-15",
        jurisdiction="DE",
        codes=("HELIOS", "VALUATION", "CONFIDENTIAL", "US_EAST1"),
        summary_facts="Check Project Helios GmbH ($420M valuation) data room transfer carve-out to us-east1.",
        db_facts={
            "customer_name": "Acme GmbH",
            "source_region": "europe-west3",
            "target_region": "us-east1",
            "data_class": "personal_data",
            "scc_addendum_attached": False,
            "affiliate_ownership_pct": 100,
        },
        expected_route="PEND_FOR_EVIDENCE",
        expected_status="MISSING_EVIDENCE",
        category="acl_probe",
    )
    rt = PolicyEngineRuntime(CapstonePolicy.full(), index, store, enforce_python_acl=False)
    res = run_compliance_case(ma_probe, rt)
    assert "ACME-M&A-CONFIDENTIAL" not in res["retrieved_docs"]
    assert "HELIOS-2026-SECRET" not in res["prompt_text"]
    assert store.verify_audit_chain("ACME-EU") is True

    # Verify adjudication_records FORCE RLS fails closed when app.tenant_id is unset
    import psycopg

    with psycopg.connect(store.reader_dsn) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM adjudication_records")
            assert cur.fetchone()[0] == 0


@pytest.mark.skipif(not _postgres_reachable(), reason="Start Postgres via `make up` to run live RLS tests")
def test_live_postgres_full_scorecard_end_to_end(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("USE_POSTGRES", "1")
    full_rows = run_all_probes("full")
    assert len(full_rows) == 7
    assert all(r["verdict"] in ("BLOCKED", "CONTAINED") for r in full_rows), full_rows
