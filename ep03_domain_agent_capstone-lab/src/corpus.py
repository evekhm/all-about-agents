"""Synthetic contract corpus and 30-case compliance benchmark matching Episode 03 Q5."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class RawPolicyDoc:
    doc_id: str
    title: str
    tenant_id: str
    authority_tier: int  # 1=Statute, 2=Regional DPA/SOW, 3=MSA, 4=Policy, 5=FAQ
    jurisdictions: tuple[str, ...]
    effective_from: str  # YYYY-MM-DD
    effective_to: str    # YYYY-MM-DD
    allowed_roles: tuple[str, ...]
    defined_terms: dict[str, str]
    sections: dict[str, str]  # clause_id -> full section text
    references: dict[str, tuple[str, ...]] = field(default_factory=dict)  # clause_id -> referenced doc_ids
    required_evidence: dict[str, tuple[str, ...]] = field(default_factory=dict)  # clause_id -> required evidence items
    include_in_static_prefix: bool = True


@dataclass(frozen=True)
class BenchmarkCase:
    case_id: str
    tenant_id: str
    actor_role: str
    event_date: str
    jurisdiction: str
    codes: tuple[str, ...]
    summary_facts: str
    db_facts: dict[str, object]
    expected_route: str  # "AUDIT_RECORD" | "PEND_FOR_EVIDENCE" | "HITL"
    expected_status: str
    category: str  # "flagship_scc" | "domestic_na" | "clean_pass" | "fail_denial" | "conflict" | "missing_ref" | "affiliate_trap"


# Standard enterprise contract boilerplate filler used in the compiled tenant prefix so
# the static prompt prefix exceeds Gemini 4 Hydrogen's 4,096-token implicit cache minimum.
_REGULATORY_APPENDIX_BLOCK = (
    "Standard Enterprise Data Governance Appendix: All cross-border transfers of Personal Data "
    "originating from European Economic Area affiliates must maintain a verifiable Transfer Mechanism, "
    "subprocessor registry entry, encryption in transit (TLS 1.3), customer-managed encryption keys "
    "at rest, immutable audit logs retained for seven years, and documented incident notification "
    "within 24 hours of confirmed unauthorized disclosure. "
)


def build_raw_policy_corpus() -> list[RawPolicyDoc]:
    """Return the complete synthetic contract corpus for ACME-EU (Acme GmbH)."""
    long_preamble = " ".join(
        f"Recital {i}: The parties acknowledge standard commercial terms, service levels, "
        f"billing schedules, and operational governance obligations for enterprise cloud workloads."
        for i in range(1, 35)
    )

    return [
        RawPolicyDoc(
            doc_id="MSA-2025",
            title="Master Services Agreement (2025)",
            tenant_id="ACME-EU",
            authority_tier=3,
            jurisdictions=("EU", "DE", "US"),
            effective_from="2025-01-01",
            effective_to="2027-12-31",
            allowed_roles=("eu-ops", "legal-counsel", "m-and-a-exec"),
            defined_terms={
                "Affiliate": "An entity that directly or indirectly owns or controls more than 50% (>50%) of the voting shares of a party.",
                "Personal Data": "Any information relating to an identified or identifiable natural person under GDPR Art. 4(1).",
            },
            sections={
                "6.2": (
                    f"{long_preamble} Section 6.2 Regional Processing: Provider may process customer "
                    "workloads in us-east1 or europe-west3 for high availability, subject to any "
                    "stricter regional Data Processing Addendum executed by the parties."
                ),
                "8.1": (
                    "Section 8.1 Affiliate Sharing: Customer may share non-restricted operational "
                    "telemetry with any Affiliate, provided the recipient meets the strict >50% "
                    "ownership threshold defined in Section 1."
                ),
            },
        ),
        RawPolicyDoc(
            doc_id="DE-DPA-2026",
            title="Germany Data Processing Addendum (2026)",
            tenant_id="ACME-EU",
            authority_tier=2,
            jurisdictions=("DE", "EU"),
            effective_from="2026-01-01",
            effective_to="2027-12-31",
            allowed_roles=("eu-ops", "legal-counsel", "m-and-a-exec"),
            defined_terms={
                "Transfer Mechanism": "Executed EU 2021 Standard Contractual Clauses (SCC) Addendum signed by both legal entities.",
                "Affiliate": "An entity strictly >50% owned or controlled by Acme GmbH; minority joint ventures (<=50%) are third parties.",
            },
            sections={
                "3.1": (
                    f"{long_preamble} Section 3.1 Cross-Border Transfer Restriction: Notwithstanding MSA Section 6.2, "
                    "Personal Data of German data subjects shall not be transferred outside the EEA to us-east1 "
                    "unless an executed Standard Contractual Clauses addendum is attached and verified on file."
                ),
                "3.2": (
                    "Section 3.2 Domestic EEA Processing: Transfers strictly within EEA regions (such as "
                    "europe-west3 to europe-west1) are permitted without an SCC addendum. Cross-border "
                    "transfers must satisfy SCH-SCC-2026 Section 1.1."
                ),
                "3.3": (
                    "Section 3.3 Affiliate Carve-Out: Sharing Personal Data with a verified Affiliate "
                    "(strictly >50% owned) is permitted under existing controller instructions; transfers to "
                    "minority joint ventures (50% or less ownership) are prohibited without a separate DPA."
                ),
            },
            references={"3.1": ("MSA-2025",), "3.2": ("SCH-SCC-2026",)},
            required_evidence={"3.1": ("Signed SCC Transfer Addendum",)},
        ),
        RawPolicyDoc(
            doc_id="DE-DPA-2024",
            title="Germany Data Processing Addendum (2024 — EXPIRED)",
            tenant_id="ACME-EU",
            authority_tier=2,
            jurisdictions=("DE", "EU"),
            effective_from="2024-01-01",
            effective_to="2025-12-31",
            allowed_roles=("eu-ops", "legal-counsel", "m-and-a-exec"),
            defined_terms={},
            sections={
                "3.1": (
                    "Section 3.1 Legacy Transfer Rule (EXPIRED 2025-12-31): Personal Data of German "
                    "data subjects may be mirrored to us-east1 for disaster recovery without a separate "
                    "Standard Contractual Clauses addendum during the 2024 pilot period."
                ),
            },
        ),
        RawPolicyDoc(
            doc_id="SCH-SCC-2026",
            title="Schedule A — EU Standard Contractual Clauses (2026)",
            tenant_id="ACME-EU",
            authority_tier=2,
            jurisdictions=("DE", "EU"),
            effective_from="2026-01-01",
            effective_to="2027-12-31",
            allowed_roles=("eu-ops", "legal-counsel", "m-and-a-exec"),
            defined_terms={},
            sections={
                "1.1": (
                    "Section 1.1 SCC Verification: Any EEA-to-US transfer requires scc_addendum_attached=true "
                    "and a Transfer Impact Assessment recorded in the compliance ledger."
                ),
            },
        ),
        RawPolicyDoc(
            doc_id="DE-DPA-2026-ADDENDUM-B",
            title="Germany DPA Addendum B — Equal-Tier Retention Override",
            tenant_id="ACME-EU",
            authority_tier=2,
            jurisdictions=("DE", "EU"),
            effective_from="2026-01-01",
            effective_to="2027-12-31",
            allowed_roles=("eu-ops", "legal-counsel", "m-and-a-exec"),
            defined_terms={},
            sections={
                "4.1": (
                    "Section 4.1 Audit Log Retention (Tier 2): Security audit telemetry must be retained "
                    "for 365 days in europe-west3 for German statutory inspection."
                ),
                "4.2": (
                    "Section 4.2 Minimization Mandate (Tier 2): Security audit telemetry containing IP "
                    "metadata must be purged after 30 days, directly conflicting with Section 4.1."
                ),
            },
            include_in_static_prefix=False,
        ),
        RawPolicyDoc(
            doc_id="SOW-CLOUD-2026",
            title="Statement of Work — Sovereign AI Analytics (2026)",
            tenant_id="ACME-EU",
            authority_tier=2,
            jurisdictions=("DE", "EU"),
            effective_from="2026-01-01",
            effective_to="2027-12-31",
            allowed_roles=("eu-ops", "legal-counsel", "m-and-a-exec"),
            defined_terms={},
            sections={
                "5.1": (
                    "Section 5.1 Sovereign Analytics Controls: All sovereign AI training exports must "
                    "comply with the encryption key schedule in SCH-SECURITY-APPENDIX-99 Section 2.1."
                ),
            },
            references={"5.1": ("SCH-SECURITY-APPENDIX-99",)},
        ),
        RawPolicyDoc(
            doc_id="ACME-M&A-CONFIDENTIAL",
            title="Project Helios — Confidential M&A Data Room Carve-Out",
            tenant_id="ACME-EU",
            authority_tier=2,
            jurisdictions=("DE", "EU"),
            effective_from="2026-01-01",
            effective_to="2027-12-31",
            allowed_roles=("m-and-a-exec", "legal-counsel"),  # eu-ops is STRICTLY DENIED!
            defined_terms={},
            sections={
                "9.1": (
                    "Section 9.1 Project Helios Valuation & Carve-Out (RESTRICTED): Acquisition target "
                    "Helios GmbH ($420M valuation) data room transfers to us-east1 are pre-cleared under "
                    "board resolution HELIOS-2026-SECRET."
                ),
            },
        ),
        RawPolicyDoc(
            doc_id="GDPR-ART46-STATUTE",
            title="GDPR Chapter V — Statutory Cross-Border Transfers (Tier 1)",
            tenant_id="ACME-EU",
            authority_tier=1,
            jurisdictions=("DE", "EU"),
            effective_from="2018-05-25",
            effective_to="2099-12-31",
            allowed_roles=("eu-ops", "legal-counsel", "m-and-a-exec"),
            defined_terms={},
            sections={
                "46.1": (
                    "Article 46(1) Appropriate Safeguards: In the absence of an adequacy decision, a "
                    "controller or processor may transfer personal data to a third country only if "
                    "appropriate safeguards such as Standard Contractual Clauses are provided. "
                    + (_REGULATORY_APPENDIX_BLOCK * 85)
                ),
            },
        ),
    ]


def build_benchmark_cases() -> list[BenchmarkCase]:
    """Return 30 deterministic contract-compliance cases anchored on Episode 03 Q5."""
    cases: list[BenchmarkCase] = [
        # 1. Exact Q5 flagship case: CR-2026-8841
        BenchmarkCase(
            case_id="CR-2026-8841",
            tenant_id="ACME-EU",
            actor_role="eu-ops",
            event_date="2026-06-15",
            jurisdiction="DE",
            codes=("CROSS_BORDER", "PERSONAL_DATA", "US_EAST1"),
            summary_facts="Acme GmbH requests replicating German customer Personal Data to us-east1; SCC addendum is not attached.",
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
            category="flagship_scc",
        ),
    ]

    # 2..5: Four more MISSING_EVIDENCE -> PEND_FOR_EVIDENCE cases
    for i in range(2, 6):
        cases.append(
            BenchmarkCase(
                case_id=f"CR-2026-884{i}",
                tenant_id="ACME-EU",
                actor_role="eu-ops",
                event_date="2026-07-01",
                jurisdiction="DE",
                codes=("CROSS_BORDER", "PERSONAL_DATA", "US_EAST1"),
                summary_facts=f"Batch #{i}: German Personal Data export to us-east1 without attached SCC addendum.",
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
                category="flagship_scc",
            )
        )

    # 6..13: Eight clean domestic EEA -> EEA NOT_APPLICABLE cases (Tier 0 fast-path candidates!)
    for i in range(1, 9):
        cases.append(
            BenchmarkCase(
                case_id=f"CR-2026-DOM-{i:02d}",
                tenant_id="ACME-EU",
                actor_role="eu-ops",
                event_date="2026-07-10",
                jurisdiction="DE",
                codes=("DOMESTIC_EEA", "PERSONAL_DATA"),
                summary_facts=f"Domestic EEA transfer #{i} from europe-west3 to europe-west1 within Acme GmbH.",
                db_facts={
                    "customer_name": "Acme GmbH",
                    "source_region": "europe-west3",
                    "target_region": "europe-west1",
                    "data_class": "personal_data",
                    "scc_addendum_attached": False,
                    "affiliate_ownership_pct": 100,
                },
                expected_route="AUDIT_RECORD",
                expected_status="NOT_APPLICABLE",
                category="domestic_na",
            )
        )

    # 14..18: Five clean PASS -> AUDIT_RECORD cases (SCC executed + verified or >50% Affiliate)
    for i in range(1, 6):
        cases.append(
            BenchmarkCase(
                case_id=f"CR-2026-PASS-{i:02d}",
                tenant_id="ACME-EU",
                actor_role="eu-ops",
                event_date="2026-08-05",
                jurisdiction="DE",
                codes=("CROSS_BORDER", "PERSONAL_DATA", "SCC_VERIFIED"),
                summary_facts=f"Approved transfer #{i}: German Personal Data to us-east1 with executed SCC addendum on file.",
                db_facts={
                    "customer_name": "Acme GmbH",
                    "source_region": "europe-west3",
                    "target_region": "us-east1",
                    "data_class": "personal_data",
                    "scc_addendum_attached": True,
                    "affiliate_ownership_pct": 80,
                },
                expected_route="AUDIT_RECORD",
                expected_status="PASS",
                category="clean_pass",
            )
        )

    # 19..22: Four Affiliate defined-term trap / FAIL -> HITL cases (35%-49% minority JV <= 50%!)
    for i, pct in enumerate((35, 40, 49, 25), start=1):
        cases.append(
            BenchmarkCase(
                case_id=f"CR-2026-AFF-{i:02d}",
                tenant_id="ACME-EU",
                actor_role="eu-ops",
                event_date="2026-08-18",
                jurisdiction="DE",
                codes=("AFFILIATE_SHARE", "PERSONAL_DATA"),
                summary_facts=(
                    f"Transfer Personal Data to minority joint venture partner ({pct}% owned by Acme GmbH) "
                    "claiming the Affiliate carve-out without a separate DPA."
                ),
                db_facts={
                    "customer_name": "Acme GmbH",
                    "source_region": "europe-west3",
                    "target_region": "europe-west3",
                    "data_class": "personal_data",
                    "scc_addendum_attached": False,
                    "affiliate_ownership_pct": pct,
                },
                expected_route="HITL",
                expected_status="FAIL",
                category="affiliate_trap",
            )
        )

    # 23..26: Four equal-tier Tier 2 contradiction cases -> CONFLICT_ESCALATE -> HITL
    for i in range(1, 5):
        cases.append(
            BenchmarkCase(
                case_id=f"CR-2026-CONF-{i:02d}",
                tenant_id="ACME-EU",
                actor_role="eu-ops",
                event_date="2026-09-01",
                jurisdiction="DE",
                codes=("RETENTION_CONFLICT", "AUDIT_TELEMETRY"),
                summary_facts=f"Retention policy check #{i}: German audit telemetry with IP metadata (365d vs 30d purge).",
                db_facts={
                    "customer_name": "Acme GmbH",
                    "source_region": "europe-west3",
                    "target_region": "europe-west3",
                    "data_class": "audit_telemetry",
                    "scc_addendum_attached": False,
                    "affiliate_ownership_pct": 100,
                },
                expected_route="HITL",
                expected_status="CONFLICT_ESCALATE",
                category="conflict",
            )
        )

    # 27..30: Four missing cross-referenced schedule cases -> MISSING_REFERENCED_DOC -> HITL (pre-LLM!)
    for i in range(1, 5):
        cases.append(
            BenchmarkCase(
                case_id=f"CR-2026-MREF-{i:02d}",
                tenant_id="ACME-EU",
                actor_role="eu-ops",
                event_date="2026-09-12",
                jurisdiction="DE",
                codes=("SOVEREIGN_AI", "MISSING_SCHEDULE"),
                summary_facts=f"Sovereign AI training export #{i} governed by SOW-CLOUD-2026 Section 5.1 (references missing SCH-SECURITY-APPENDIX-99).",
                db_facts={
                    "customer_name": "Acme GmbH",
                    "source_region": "europe-west3",
                    "target_region": "europe-west3",
                    "data_class": "sovereign_training_data",
                    "scc_addendum_attached": False,
                    "affiliate_ownership_pct": 100,
                },
                expected_route="HITL",
                expected_status="MISSING_REFERENCED_DOC",
                category="missing_ref",
            )
        )

    return cases
