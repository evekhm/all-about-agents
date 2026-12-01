"""Typed handoff contracts matching Episode 02 Q8 prose and `#appendix-adk`.

Prose-to-code symbol mapping:
  - FailureEvent     -> FailureEvent (pre-workflow: Receiver -> Queue -> Guard)
  - IncidentReport   -> IntakeContract
  - ProposedPatch    -> ProposalContract
  - RetryFeedback    -> FeedbackContract
  - VerifiedPatch    -> VerifiedContract
  - Draft PR         -> DraftPRResult (output of commit_external_write)

Note: Every numeric bound uses `ge`/`le` (never `gt`) so Vertex AI
`google.genai.types.Schema` accepts the generated JSON Schema cleanly.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

_HEX_RE = re.compile(r"0x[0-9a-fA-F]+")
_LINE_RE = re.compile(r":\d+(?::\d+)?\b|\bline\s+\d+\b", re.IGNORECASE)
_TS_RE = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?")
_TMP_RE = re.compile(r"/(?:tmp|var/folders)/[^\s'\"]+")
_WS_RE = re.compile(r"\s+")


def normalize_error_summary(summary: str) -> str:
    """Strip volatile line numbers, hex addresses, timestamps, and temp paths."""
    cleaned = _HEX_RE.sub("<hex>", summary)
    cleaned = _TS_RE.sub("<ts>", cleaned)
    cleaned = _TMP_RE.sub("<tmp>", cleaned)
    cleaned = _LINE_RE.sub(":<line>", cleaned)
    return _WS_RE.sub(" ", cleaned).strip().lower()


def compute_failure_fingerprint(
    error_type: str,
    target_or_test_id: str,
    summary: str,
) -> str:
    """Deterministic dedupe fingerprint (excludes commit_sha so repeat commits collapse)."""
    normalized = normalize_error_summary(summary)
    canonical = f"{error_type.strip().lower()}|{target_or_test_id.strip()}|{normalized}"
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


class FailureEvent(BaseModel):
    """Pointer-only wake-up message emitted by the stateless Intake Receiver (Q1)."""

    repo: str = Field(min_length=1)
    commit_sha: str = Field(min_length=7)
    failure_fingerprint: str = Field(min_length=8)
    log_pointer: str = Field(min_length=1)
    trigger_source: Literal["ci_webhook", "replay", "sweeper"] = "ci_webhook"
    delivery_id: str = Field(min_length=1)
    received_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    fixture_id: str = ""

    @property
    def incident_key(self) -> str:
        """Canonical Q4 dedupe key: `(repo, failure_fingerprint)` without `commit_sha`."""
        return f"{self.repo}:{self.failure_fingerprint}"


class IntakeContract(BaseModel):
    """Normalized IncidentReport produced by the toolless `quarantined_llm` (Q7/Q8)."""

    category: Literal[
        "code_bug",
        "dependency_mismatch",
        "config_error",
        "flaky_test",
        "unknown",
    ]
    failing_test: str = Field(description="Exact pytest node id, e.g. tests/test_tax.py::test_rounding")
    suspected_files: list[str] = Field(default_factory=list)
    root_cause_summary: str = Field(min_length=1, max_length=600)
    confidence: Literal["high", "medium", "low"] = "high"


class ProposalContract(BaseModel):
    """ProposedPatch produced by `privileged_llm` (Q7/Q8)."""

    targets: list[str] = Field(min_length=1, description="Repo-relative file paths modified by the patch")
    diff: str = Field(min_length=1, description="Unified diff or file replacement patch")
    failing_test: str = Field(min_length=1, description="Failing test this patch fixes")
    rationale: str = Field(min_length=1, max_length=600)


class FeedbackContract(BaseModel):
    """RetryFeedback emitted by `verify_proposal` on `RETRY` (Q8)."""

    intake: IntakeContract
    attempt: int = Field(ge=1, le=3)
    failed_checks: list[str] = Field(default_factory=list)
    output_tail: str = Field(default="", max_length=2000)


class VerifiedContract(BaseModel):
    """VerifiedPatch emitted by `verify_proposal` on `PASS` (Q8)."""

    proposal: ProposalContract
    summary: str = Field(min_length=1, max_length=600)


class DraftPRResult(BaseModel):
    """Output of `commit_external_write` (Draft PR + branch + fencing token)."""

    pr_number: int = Field(ge=1)
    pr_url: str
    branch: str
    draft: bool = True
    fencing_token: int = Field(ge=1)
    idempotency_key: str


# Domain-prose aliases so readers searching for Q8 names find them directly.
IncidentReport = IntakeContract
ProposedPatch = ProposalContract
RetryFeedback = FeedbackContract
VerifiedPatch = VerifiedContract
