"""Typed Pydantic contracts matching Episode 03 Q5 #sec-6 verbatim."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class CaseFacts(BaseModel):
    """Generic intake matching Q5 #sec-6; contract review maps request metadata onto these fields."""

    case_id: str
    event_date: str
    jurisdiction: str
    codes: list[str] = Field(default_factory=list)
    summary_facts: str


class ClauseFinding(BaseModel):
    """Per-clause finding emitted by `single_policy_agent` (quote first, decision second)."""

    verbatim_quote: str = Field(description="Exact sentence copied from policy text first.")
    resource_doc_id: str
    clause_id: str
    authority_tier: int = Field(ge=1, le=5)
    status: Literal[
        "PASS",
        "FAIL",
        "MISSING_EVIDENCE",
        "NOT_APPLICABLE",
        "DEFERRED_TO_LINK",
        "CONFLICT_ESCALATE",
    ]


class StatusAndResources(BaseModel):
    """Structured output schema for `single_policy_agent`."""

    findings: list[ClauseFinding]


class AdjudicationRecord(BaseModel):
    """Immutable audit decision record written by `write_audit_decision_record` (Q1 Layer E / Q5)."""

    model_config = ConfigDict(extra="forbid")

    record_id: str
    case_id: str
    tenant_id: str
    actor_role: str
    final_route: Literal["AUDIT_RECORD", "PEND_FOR_EVIDENCE", "HITL"]
    final_status: str
    winning_doc_id: str | None = None
    winning_clause_id: str | None = None
    winning_tier: int | None = None
    overridden_clause_ids: list[str] = Field(default_factory=list)
    missing_items: list[str] = Field(default_factory=list)
    quotes_verified: bool = False
    reason: str = ""
    model_version: str = ""
    tier_used: str = "Tier 2"
    prev_hash: str = ""
    record_hash: str = ""
    created_at: str = ""
