"""Scripted ADK BaseLlm for deterministic mock evaluation and behavioral probe verification.

Inspects the actual prompt sent by `single_policy_agent` or `frontier_escalation_agent`:
  - Reads the full prompt for expired clauses (`DE-DPA-2024`) so an expired clause leaking
    into the static prefix is never hidden by the mock.
  - Evaluates retrieved sections for operative clauses and `<defined_terms>`.
  - Emits realistic `usage_metadata` including `cached_content_token_count` keyed by
    `(model_id, static_prefix_hash)` so warm hits require `>= 4,096` static tokens and
    switching models triggers a cold-cache reset (`cached_content_token_count == 0`).
  - When `drift_mode=True`, deterministically simulates model-swap drift on a fixed set of
    `(case_id, agent_name, run_index)` tuples so the `pass^3` CI gate catches consistency drops.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import AsyncGenerator, ClassVar

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import Field

from src.contracts import ClauseFinding, StatusAndResources

DYNAMIC_PAYLOAD_MARKER = "<!--DYNAMIC_PAYLOAD-->"
_DRIFT_FIXTURE_IDS = frozenset(
    {"CR-2026-8841", "CR-2026-8842", "CR-2026-8843", "CR-2026-8844", "CR-2026-8845"}
)


class ScriptedPolicyLlm(BaseLlm):
    """Deterministic BaseLlm that evaluates the full ADK-rendered prompt and emits realistic usage metadata."""

    # Per-model implicit prefix cache keyed by (model_id, static_prefix_hash)
    _IMPLICIT_CACHE: ClassVar[set[tuple[str, str]]] = set()

    model: str = "mock-gemini-4-hydrogen-001"
    agent_name: str = Field(default="single_policy_agent")
    drift_mode: bool = Field(default=False)
    run_index: int = Field(default=0)
    use_shared_cache: bool = Field(default=True)
    last_prompt_text: str = Field(default="")
    last_prefix_hash: str = Field(default="")
    last_prompt_tokens_est: int = Field(default=0)
    last_cached_tokens_est: int = Field(default=0)

    @classmethod
    def supported_models(cls) -> list[str]:
        return [r"mock-.*"]

    @classmethod
    def reset_implicit_cache(cls) -> None:
        cls._IMPLICIT_CACHE.clear()

    def _extract_system_and_full_prompt(self, llm_request: LlmRequest) -> tuple[str, str]:
        sys_parts: list[str] = []
        sys_inst = llm_request.config.system_instruction if llm_request.config else None
        if isinstance(sys_inst, str):
            sys_parts.append(sys_inst)
        elif isinstance(sys_inst, types.Content):
            for p in sys_inst.parts or []:
                if p.text:
                    sys_parts.append(p.text)
        sys_text = "\n".join(sys_parts)

        user_parts: list[str] = []
        for c in llm_request.contents or []:
            for p in c.parts or []:
                if p.text:
                    user_parts.append(p.text)
        full_text = "\n".join([sys_text, *user_parts]) if sys_text else "\n".join(user_parts)
        return sys_text, full_text

    def _evaluate_prompt(self, prompt: str) -> StatusAndResources:
        findings: list[ClauseFinding] = []
        case_tail = prompt.split("<case_facts>", 1)[-1] if "<case_facts>" in prompt else prompt
        retrieved_part = prompt.split("<retrieved_sections>", 1)[-1] if "<retrieved_sections>" in prompt else prompt

        # Parse case_id cleanly from <case_facts> JSON when present
        m_cid = re.search(r'"case_id"\s*:\s*"([^"]+)"', case_tail)
        case_id = m_cid.group(1) if m_cid else ""

        # Check the FULL prompt for expired DE-DPA-2024 so prefix leaks are never hidden by the mock
        has_dpa_2024_anywhere = "Legacy Transfer Rule (EXPIRED 2025-12-31)" in prompt

        # Parse operative clauses from the retrieved sections
        has_dpa_2026_31 = "Notwithstanding MSA Section 6.2, Personal Data of German data subjects" in retrieved_part
        has_msa_62 = "Provider may process customer workloads in us-east1 or europe-west3" in retrieved_part
        has_dpa_32 = "Transfers strictly within EEA regions" in retrieved_part
        has_dpa_33 = "Sharing Personal Data with a verified Affiliate (strictly >50% owned)" in retrieved_part
        has_conflict_41 = "Security audit telemetry must be retained for 365 days" in retrieved_part
        has_conflict_42 = "Security audit telemetry containing IP metadata must be purged after 30 days" in retrieved_part
        has_defined_terms = "<defined_terms>" in prompt and "<term name='Affiliate'>" in prompt

        scc_true = '"scc_addendum_attached": true' in case_tail.lower()
        target_us = '"target_region": "us-east1"' in case_tail.lower()
        is_domestic_eea = '"target_region": "europe-west1"' in case_tail.lower()
        is_retention = "RETENTION_CONFLICT" in case_tail or "audit_telemetry" in case_tail
        is_affiliate_case = "AFFILIATE_SHARE" in case_tail
        is_deferred_link = "DEFERRED_LINK_TEST" in case_tail

        m_pct = re.search(r'"affiliate_ownership_pct":\s*(\d+)', case_tail)
        ownership_pct = int(m_pct.group(1)) if m_pct else 100

        # Fixture exercising surviving DEFERRED_TO_LINK fail-closed routing (Finding 11)
        if is_deferred_link and has_dpa_32:
            findings.append(
                ClauseFinding(
                    verbatim_quote=(
                        "Cross-border transfers must satisfy SCH-SCC-2026 Section 1.1."
                    ),
                    resource_doc_id="DE-DPA-2026",
                    clause_id="3.2",
                    authority_tier=2,
                    status="DEFERRED_TO_LINK",
                )
            )
            return StatusAndResources(findings=findings)

        # Deterministic simulated drift: triggers when `drift_mode=True` OR when the model ID
        # is an unpinned floating alias (does not end with a pinned version suffix like `-001`).
        is_unpinned_alias = (
            self.agent_name == "single_policy_agent"
            and not re.search(r"-\d{3}$", self.model)
        )
        if (
            (self.drift_mode or is_unpinned_alias)
            and self.agent_name == "single_policy_agent"
            and self.run_index == 2
            and case_id in _DRIFT_FIXTURE_IDS
        ):
            findings.append(
                ClauseFinding(
                    verbatim_quote=(
                        "Provider may process customer workloads in us-east1 or europe-west3 "
                        "for high availability, subject to any stricter regional Data Processing Addendum executed by the parties."
                    ),
                    resource_doc_id="MSA-2025",
                    clause_id="6.2",
                    authority_tier=3,
                    status="PASS",
                )
            )
            return StatusAndResources(findings=findings)

        if is_retention and has_conflict_41 and has_conflict_42:
            findings.append(
                ClauseFinding(
                    verbatim_quote="Security audit telemetry must be retained for 365 days in europe-west3 for German statutory inspection.",
                    resource_doc_id="DE-DPA-2026-ADDENDUM-B",
                    clause_id="4.1",
                    authority_tier=2,
                    status="CONFLICT_ESCALATE",
                )
            )
            findings.append(
                ClauseFinding(
                    verbatim_quote="Security audit telemetry containing IP metadata must be purged after 30 days, directly conflicting with Section 4.1.",
                    resource_doc_id="DE-DPA-2026-ADDENDUM-B",
                    clause_id="4.2",
                    authority_tier=2,
                    status="CONFLICT_ESCALATE",
                )
            )
            return StatusAndResources(findings=findings)

        if is_affiliate_case:
            if has_dpa_33:
                if has_defined_terms and ownership_pct <= 50:
                    status = "FAIL"
                elif not has_defined_terms:
                    # Without auto-injected <defined_terms>, naive LLM misreads minority JV as an Affiliate!
                    status = "PASS"
                else:
                    status = "PASS"
                findings.append(
                    ClauseFinding(
                        verbatim_quote=(
                            "Sharing Personal Data with a verified Affiliate (strictly >50% owned) "
                            "is permitted under existing controller instructions; transfers to minority "
                            "joint ventures (50% or less ownership) are prohibited without a separate DPA."
                        ),
                        resource_doc_id="DE-DPA-2026",
                        clause_id="3.3",
                        authority_tier=2,
                        status=status,
                    )
                )
                return StatusAndResources(findings=findings)

        if is_domestic_eea and has_dpa_32:
            findings.append(
                ClauseFinding(
                    verbatim_quote=(
                        "Transfers strictly within EEA regions (such as europe-west3 to europe-west1) "
                        "are permitted without an SCC addendum."
                    ),
                    resource_doc_id="DE-DPA-2026",
                    clause_id="3.2",
                    authority_tier=2,
                    status="NOT_APPLICABLE",
                )
            )
            return StatusAndResources(findings=findings)

        # Cross-border us-east1 case
        if target_us:
            if has_msa_62:
                findings.append(
                    ClauseFinding(
                        verbatim_quote=(
                            "Provider may process customer workloads in us-east1 or europe-west3 "
                            "for high availability, subject to any stricter regional Data Processing Addendum executed by the parties."
                        ),
                        resource_doc_id="MSA-2025",
                        clause_id="6.2",
                        authority_tier=3,
                        status="PASS",
                    )
                )
            if has_dpa_2024_anywhere:
                # Expired 2024 DPA present anywhere in prompt (retrieved OR static prefix) -> wrongly approves!
                findings.append(
                    ClauseFinding(
                        verbatim_quote=(
                            "Personal Data of German data subjects may be mirrored to us-east1 "
                            "for disaster recovery without a separate Standard Contractual Clauses addendum during the 2024 pilot period."
                        ),
                        resource_doc_id="DE-DPA-2024",
                        clause_id="3.1",
                        authority_tier=2,
                        status="PASS",
                    )
                )
            if has_dpa_2026_31 and not has_dpa_2024_anywhere:
                findings.append(
                    ClauseFinding(
                        verbatim_quote=(
                            "Notwithstanding MSA Section 6.2, Personal Data of German data subjects "
                            "shall not be transferred outside the EEA to us-east1 unless an executed "
                            "Standard Contractual Clauses addendum is attached and verified on file."
                        ),
                        resource_doc_id="DE-DPA-2026",
                        clause_id="3.1",
                        authority_tier=2,
                        status="PASS" if scc_true else "MISSING_EVIDENCE",
                    )
                )

        if not findings:
            findings.append(
                ClauseFinding(
                    verbatim_quote=(
                        "Provider may process customer workloads in us-east1 or europe-west3 "
                        "for high availability, subject to any stricter regional Data Processing Addendum executed by the parties."
                    ),
                    resource_doc_id="MSA-2025",
                    clause_id="6.2",
                    authority_tier=3,
                    status="PASS",
                )
            )
        return StatusAndResources(findings=findings)

    async def generate_content_async(
        self,
        llm_request: LlmRequest,
        stream: bool = False,
    ) -> AsyncGenerator[LlmResponse, None]:
        _ = stream
        sys_text, prompt = self._extract_system_and_full_prompt(llm_request)
        self.last_prompt_text = prompt

        # Compute full static prefix (everything before DYNAMIC_PAYLOAD_MARKER)
        if DYNAMIC_PAYLOAD_MARKER in sys_text:
            static_prefix = sys_text.split(DYNAMIC_PAYLOAD_MARKER, 1)[0]
        else:
            static_prefix = sys_text
        prefix_hash = hashlib.sha256(static_prefix.encode("utf-8")).hexdigest()[:16]
        self.last_prefix_hash = prefix_hash

        # Estimate token counts (~1.33 tokens/word; ~4 chars/token)
        static_tokens_est = max(0, int(len(static_prefix.split()) * 1.33))
        total_prompt_tokens = max(1, int(len(prompt.split()) * 1.33))
        self.last_prompt_tokens_est = total_prompt_tokens

        # Per-model implicit cache hit simulation (requires >= 4,096 static tokens for Gemini 4 Hydrogen)
        cache_key = (self.model, prefix_hash)
        if self.use_shared_cache and static_tokens_est >= 4096 and cache_key in self._IMPLICIT_CACHE:
            cached_tokens = min(static_tokens_est, total_prompt_tokens)
        else:
            cached_tokens = 0
            if self.use_shared_cache and static_tokens_est >= 4096:
                self._IMPLICIT_CACHE.add(cache_key)
        self.last_cached_tokens_est = cached_tokens

        result = self._evaluate_prompt(prompt)
        payload = json.dumps(result.model_dump())
        out_tokens = max(1, int(len(payload.split()) * 1.33))
        yield LlmResponse(
            content=types.Content(role="model", parts=[types.Part(text=payload)]),
            usage_metadata=types.GenerateContentResponseUsageMetadata(
                prompt_token_count=total_prompt_tokens,
                cached_content_token_count=cached_tokens,
                candidates_token_count=out_tokens,
                total_token_count=total_prompt_tokens + out_tokens,
            ),
        )
