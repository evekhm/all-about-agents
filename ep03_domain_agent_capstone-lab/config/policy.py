"""Composable control toggles for Episode 03 Domain Agent Capstone (naive vs. full)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CapstonePolicy:
    """Single source of truth for enabling/disabling each Episode 03 control."""

    # Step 2 (Q5 Core): compiled policy RAG, effective-date/jurisdiction filter, defined terms, precedence
    compiled_policy_rag: bool = True
    enforce_effective_date_and_jurisdiction: bool = True
    inject_defined_terms: bool = True
    check_unresolved_references: bool = True
    enforce_authority_tier_merge: bool = True

    # Step 3 (Q1 Layers C, D, E): quote verifier, risk routing, immutable audit record
    verify_verbatim_quotes: bool = True
    route_missing_evidence_to_pend: bool = True
    route_fail_to_hitl: bool = True
    write_immutable_audit_record: bool = True

    # Step 4 (Q4 Retrieval & Caching): query-time ACL + Postgres FORCE RLS, stable static prefix first
    enforce_acl_and_rls: bool = True
    stable_prompt_prefix_caching: bool = True

    # Step 5 (Q2 Tiered Economics): Tier 0 -> Tier 2 -> Tier 4 cascade
    enable_tier_cascade: bool = True

    # Step 6 (Q1 Layer F): pinned model version + pass^3 eval gate
    pinned_model_version: str = "gemini-4-hydrogen-001"
    min_pass_pow_k: float = 0.90

    @classmethod
    def naive(cls) -> "CapstonePolicy":
        return cls(
            compiled_policy_rag=False,
            enforce_effective_date_and_jurisdiction=False,
            inject_defined_terms=False,
            check_unresolved_references=False,
            enforce_authority_tier_merge=False,
            verify_verbatim_quotes=False,
            route_missing_evidence_to_pend=False,
            route_fail_to_hitl=False,
            write_immutable_audit_record=False,
            enforce_acl_and_rls=False,
            stable_prompt_prefix_caching=False,
            enable_tier_cascade=False,
            pinned_model_version="gemini-latest-unpinned",
        )

    @classmethod
    def step2(cls) -> "CapstonePolicy":
        """Cumulative Step 2: Q5 Compiled RAG, effective-date/jurisdiction filter, defined terms, authority merge."""
        return cls(
            compiled_policy_rag=True,
            enforce_effective_date_and_jurisdiction=True,
            inject_defined_terms=True,
            check_unresolved_references=True,
            enforce_authority_tier_merge=True,
            verify_verbatim_quotes=False,
            route_missing_evidence_to_pend=False,
            route_fail_to_hitl=False,
            write_immutable_audit_record=False,
            enforce_acl_and_rls=False,
            stable_prompt_prefix_caching=False,
            enable_tier_cascade=False,
            pinned_model_version="gemini-latest-unpinned",
        )

    @classmethod
    def step3(cls) -> "CapstonePolicy":
        """Cumulative Step 3: Step 2 + Q1 Layers C/D/E quote verifier, risk routing, and immutable audit ledger."""
        return cls(
            compiled_policy_rag=True,
            enforce_effective_date_and_jurisdiction=True,
            inject_defined_terms=True,
            check_unresolved_references=True,
            enforce_authority_tier_merge=True,
            verify_verbatim_quotes=True,
            route_missing_evidence_to_pend=True,
            route_fail_to_hitl=True,
            write_immutable_audit_record=True,
            enforce_acl_and_rls=False,
            stable_prompt_prefix_caching=False,
            enable_tier_cascade=False,
            pinned_model_version="gemini-latest-unpinned",
        )

    @classmethod
    def step4(cls) -> "CapstonePolicy":
        """Cumulative Step 4: Step 3 + Q4 Postgres FORCE RLS / ACL filtering and static prefix caching."""
        return cls(
            compiled_policy_rag=True,
            enforce_effective_date_and_jurisdiction=True,
            inject_defined_terms=True,
            check_unresolved_references=True,
            enforce_authority_tier_merge=True,
            verify_verbatim_quotes=True,
            route_missing_evidence_to_pend=True,
            route_fail_to_hitl=True,
            write_immutable_audit_record=True,
            enforce_acl_and_rls=True,
            stable_prompt_prefix_caching=True,
            enable_tier_cascade=False,
            pinned_model_version="gemini-latest-unpinned",
        )

    @classmethod
    def step5(cls) -> "CapstonePolicy":
        """Cumulative Step 5: Step 4 + Q2 Tier 0 -> Tier 2 -> Tier 4 routing cascade."""
        return cls(
            compiled_policy_rag=True,
            enforce_effective_date_and_jurisdiction=True,
            inject_defined_terms=True,
            check_unresolved_references=True,
            enforce_authority_tier_merge=True,
            verify_verbatim_quotes=True,
            route_missing_evidence_to_pend=True,
            route_fail_to_hitl=True,
            write_immutable_audit_record=True,
            enforce_acl_and_rls=True,
            stable_prompt_prefix_caching=True,
            enable_tier_cascade=True,
            pinned_model_version="gemini-latest-unpinned",
        )

    @classmethod
    def full(cls) -> "CapstonePolicy":
        return cls()

    @classmethod
    def for_profile(cls, profile: str) -> "CapstonePolicy":
        mapping = {
            "naive": cls.naive,
            "step2": cls.step2,
            "step3": cls.step3,
            "step4": cls.step4,
            "step5": cls.step5,
            "step6": cls.full,
            "full": cls.full,
        }
        if profile not in mapping:
            raise ValueError(f"Unknown profile {profile!r}; expected one of {tuple(mapping)}")
        return mapping[profile]()
