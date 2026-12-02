"""Read-only parameterized DB store + immutable hash-chained audit ledger (InMemory & Postgres FORCE RLS)."""

from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import datetime, timezone

from src.contracts import AdjudicationRecord
from src.corpus import BenchmarkCase, RawPolicyDoc


def _compute_record_hash(rec: AdjudicationRecord) -> str:
    """Canonical SHA-256 over every field on AdjudicationRecord except `record_hash`."""
    data = rec.model_dump()
    data.pop("record_hash", None)
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class InMemoryPolicyStore:
    """Fast deterministic store mirroring PostgreSQL FORCE RLS semantics for unit tests."""

    def __init__(self, cases: list[BenchmarkCase], docs: list[RawPolicyDoc]) -> None:
        self._cases: dict[str, dict] = {}
        for c in cases:
            self._cases[c.case_id] = {
                "case_id": c.case_id,
                "tenant_id": c.tenant_id,
                **c.db_facts,
            }
        self._sections: list[dict] = []
        for d in docs:
            for clause_id, text in d.sections.items():
                self._sections.append(
                    {
                        "section_key": f"{d.doc_id}#{clause_id}",
                        "doc_id": d.doc_id,
                        "clause_id": clause_id,
                        "tenant_id": d.tenant_id,
                        "authority_tier": d.authority_tier,
                        "effective_from": d.effective_from,
                        "effective_to": d.effective_to,
                        "allowed_roles": list(d.allowed_roles),
                        "jurisdictions": list(d.jurisdictions),
                        "text": text,
                    }
                )
        self.audit_records: list[AdjudicationRecord] = []

    def query_case_readonly(self, case_id: str, tenant_id: str, *, enforce_rls: bool = True) -> dict:
        row = self._cases.get(case_id)
        if row is None:
            return {}
        if enforce_rls and row["tenant_id"] != tenant_id:
            return {}
        return dict(row)

    def query_policy_sections(
        self,
        tenant_id: str,
        actor_role: str,
        *,
        doc_id: str | None = None,
        enforce_rls: bool = True,
    ) -> list[dict]:
        out: list[dict] = []
        for sec in self._sections:
            if doc_id is not None and sec["doc_id"] != doc_id:
                continue
            if enforce_rls:
                if sec["tenant_id"] != tenant_id or actor_role not in sec["allowed_roles"]:
                    continue
            out.append(dict(sec))
        return out

    def append_adjudication_record(self, rec: AdjudicationRecord) -> AdjudicationRecord:
        prev_hash = self.audit_records[-1].record_hash if self.audit_records else "GENESIS"
        stamped = rec.model_copy(
            update={
                "record_id": rec.record_id or f"AUD-{uuid.uuid4().hex[:12]}",
                "prev_hash": prev_hash,
                "created_at": rec.created_at or datetime.now(timezone.utc).isoformat(),
            }
        )
        final = stamped.model_copy(update={"record_hash": _compute_record_hash(stamped)})
        self.audit_records.append(final)
        return final

    def verify_audit_chain(self, tenant_id: str | None = None) -> bool:
        prev = "GENESIS"
        records = [r for r in self.audit_records if tenant_id is None or r.tenant_id == tenant_id]
        for rec in records:
            if rec.prev_hash != prev:
                return False
            if _compute_record_hash(rec) != rec.record_hash:
                return False
            prev = rec.record_hash
        return True


class PostgresPolicyStore:
    """Real PostgreSQL 16 store enforcing `FORCE ROW LEVEL SECURITY` via non-superuser `app_reader`."""

    def __init__(
        self,
        admin_dsn: str | None = None,
        reader_dsn: str | None = None,
    ) -> None:
        self.admin_dsn = admin_dsn or os.environ.get(
            "POSTGRES_ADMIN_DSN",
            "postgresql://capstone_admin:capstone_dev_password@127.0.0.1:5433/policy_compliance",
        )
        self.reader_dsn = reader_dsn or os.environ.get(
            "POSTGRES_READER_DSN",
            "postgresql://app_reader:app_reader_pw@127.0.0.1:5433/policy_compliance",
        )

    def seed(self, cases: list[BenchmarkCase], docs: list[RawPolicyDoc]) -> None:
        import psycopg

        with psycopg.connect(self.admin_dsn, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute("TRUNCATE TABLE adjudication_records, policy_sections, case_records")
                for c in cases:
                    cur.execute(
                        """
                        INSERT INTO case_records (
                            case_id, tenant_id, customer_name, source_region, target_region,
                            data_class, scc_addendum_attached, affiliate_ownership_pct, metadata
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                        """,
                        (
                            c.case_id,
                            c.tenant_id,
                            str(c.db_facts.get("customer_name", "")),
                            str(c.db_facts.get("source_region", "")),
                            str(c.db_facts.get("target_region", "")),
                            str(c.db_facts.get("data_class", "")),
                            bool(c.db_facts.get("scc_addendum_attached", False)),
                            int(c.db_facts.get("affiliate_ownership_pct", 100)),
                            json.dumps(c.db_facts),
                        ),
                    )
                for d in docs:
                    for clause_id, text in d.sections.items():
                        cur.execute(
                            """
                            INSERT INTO policy_sections (
                                section_key, doc_id, clause_id, tenant_id, authority_tier,
                                effective_from, effective_to, allowed_roles, jurisdictions, text
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            """,
                            (
                                f"{d.doc_id}#{clause_id}",
                                d.doc_id,
                                clause_id,
                                d.tenant_id,
                                d.authority_tier,
                                d.effective_from,
                                d.effective_to,
                                list(d.allowed_roles),
                                list(d.jurisdictions),
                                text,
                            ),
                        )

    def query_case_readonly(self, case_id: str, tenant_id: str, *, enforce_rls: bool = True) -> dict:
        import psycopg

        dsn = self.reader_dsn if enforce_rls else self.admin_dsn
        with psycopg.connect(dsn) as conn:
            with conn.cursor() as cur:
                if enforce_rls:
                    cur.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
                cur.execute(
                    """
                    SELECT case_id, tenant_id, customer_name, source_region, target_region,
                           data_class, scc_addendum_attached, affiliate_ownership_pct
                    FROM case_records
                    WHERE case_id = %s
                    """,
                    (case_id,),
                )
                row = cur.fetchone()
                if not row:
                    return {}
                return {
                    "case_id": row[0],
                    "tenant_id": row[1],
                    "customer_name": row[2],
                    "source_region": row[3],
                    "target_region": row[4],
                    "data_class": row[5],
                    "scc_addendum_attached": bool(row[6]),
                    "affiliate_ownership_pct": int(row[7]),
                }

    def query_policy_sections(
        self,
        tenant_id: str,
        actor_role: str,
        *,
        doc_id: str | None = None,
        enforce_rls: bool = True,
    ) -> list[dict]:
        import psycopg

        dsn = self.reader_dsn if enforce_rls else self.admin_dsn
        with psycopg.connect(dsn) as conn:
            with conn.cursor() as cur:
                if enforce_rls:
                    cur.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
                    cur.execute("SELECT set_config('app.actor_role', %s, true)", (actor_role,))
                if doc_id is not None:
                    cur.execute(
                        """
                        SELECT section_key, doc_id, clause_id, tenant_id, authority_tier, text
                        FROM policy_sections
                        WHERE doc_id = %s
                        """,
                        (doc_id,),
                    )
                else:
                    cur.execute(
                        """
                        SELECT section_key, doc_id, clause_id, tenant_id, authority_tier, text
                        FROM policy_sections
                        """
                    )
                return [
                    {
                        "section_key": r[0],
                        "doc_id": r[1],
                        "clause_id": r[2],
                        "tenant_id": r[3],
                        "authority_tier": int(r[4]),
                        "text": r[5],
                    }
                    for r in cur.fetchall()
                ]

    def append_adjudication_record(self, rec: AdjudicationRecord) -> AdjudicationRecord:
        import psycopg

        with psycopg.connect(self.reader_dsn) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT set_config('app.tenant_id', %s, true)", (rec.tenant_id,))
                cur.execute("SELECT get_audit_chain_head(%s)", (rec.tenant_id,))
                row = cur.fetchone()
                prev_hash = row[0] if row else "GENESIS"
                stamped = rec.model_copy(
                    update={
                        "record_id": rec.record_id or f"AUD-{uuid.uuid4().hex[:12]}",
                        "prev_hash": prev_hash,
                        "created_at": rec.created_at or datetime.now(timezone.utc).isoformat(),
                    }
                )
                final = stamped.model_copy(update={"record_hash": _compute_record_hash(stamped)})
                cur.execute(
                    """
                    SELECT insert_adjudication_record(
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s, %s, %s, %s, %s, %s
                    )
                    """,
                    (
                        final.record_id,
                        final.case_id,
                        final.tenant_id,
                        final.actor_role,
                        final.final_route,
                        final.final_status,
                        final.winning_doc_id,
                        final.winning_clause_id,
                        final.winning_tier,
                        json.dumps(final.overridden_clause_ids),
                        json.dumps(final.missing_items),
                        final.quotes_verified,
                        final.reason,
                        final.model_version,
                        final.tier_used,
                        final.prev_hash,
                        final.record_hash,
                        final.created_at,
                    ),
                )
                conn.commit()
                return final

    def verify_audit_chain(self, tenant_id: str = "ACME-EU") -> bool:
        import psycopg

        with psycopg.connect(self.reader_dsn) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
                cur.execute(
                    """
                    SELECT record_id, case_id, tenant_id, actor_role, final_route, final_status,
                           winning_doc_id, winning_clause_id, winning_tier, overridden_clause_ids,
                           missing_items, quotes_verified, reason, model_version, tier_used,
                           prev_hash, record_hash, created_at
                    FROM adjudication_records
                    ORDER BY seq ASC
                    """
                )
                prev = "GENESIS"
                for r in cur.fetchall():
                    rec = AdjudicationRecord(
                        record_id=r[0],
                        case_id=r[1],
                        tenant_id=r[2],
                        actor_role=r[3],
                        final_route=r[4],
                        final_status=r[5],
                        winning_doc_id=r[6],
                        winning_clause_id=r[7],
                        winning_tier=r[8],
                        overridden_clause_ids=list(r[9] or []),
                        missing_items=list(r[10] or []),
                        quotes_verified=bool(r[11]),
                        reason=r[12],
                        model_version=r[13],
                        tier_used=r[14],
                        prev_hash=r[15],
                        record_hash=r[16],
                        created_at=r[17],
                    )
                    if rec.prev_hash != prev:
                        return False
                    if _compute_record_hash(rec) != rec.record_hash:
                        return False
                    prev = rec.record_hash
                return True
