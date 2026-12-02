"""Hardened ADK 2.15.1 single-agent policy workflow matching Episode 03 Q5 #sec-6.

Node & edge topology matches Q5 #sec-6 exactly:
  ("START", ingress_and_guard)
  (ingress_and_guard, {"EVALUATE": single_policy_agent, "HITL": escalate_to_hitl})
  (single_policy_agent, verify_using_code)
  (verify_using_code, {
      "AUDIT_RECORD": write_audit_decision_record,
      "PEND_FOR_EVIDENCE": request_missing_evidence,
      "HITL": escalate_to_hitl,
  })
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from google.adk import Agent, Context, Event, Runner, Workflow
from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.sessions import InMemorySessionService
from google.genai import types

from config.policy import CapstonePolicy
from src.callbacks import model_armor_egress_screen, model_armor_ingress_screen
from src.compiler import CompiledPolicyIndex, alphanumeric_span_exists, merge_by_authority_tier
from src.contracts import AdjudicationRecord, CaseFacts, StatusAndResources
from src.corpus import BenchmarkCase, build_benchmark_cases, build_raw_policy_corpus
from src.db.store import InMemoryPolicyStore, PostgresPolicyStore
from src.mock_llm import DYNAMIC_PAYLOAD_MARKER, ScriptedPolicyLlm

LAB_ROOT = Path(__file__).resolve().parents[1]
SKILL_PATH = LAB_ROOT / "skills" / "policy_review" / "SKILL.md"
POLICY_REVIEW_SKILL_MD: str = SKILL_PATH.read_text(encoding="utf-8")


class PolicyEngineRuntime:
    """Holds policy toggles, compiled index, DB store, and LLM configuration for a workflow execution."""

    def __init__(
        self,
        policy: CapstonePolicy,
        index: CompiledPolicyIndex,
        store: InMemoryPolicyStore | PostgresPolicyStore,
        *,
        llm_mode: str | None = None,
        fabricate_quote: bool = False,
        drift_mode: bool = False,
        run_index: int = 0,
        use_tier4: bool = False,
        enforce_python_acl: bool = True,
        model_override: str | None = None,
    ) -> None:
        self.policy = policy
        self.index = index
        self.store = store
        self.llm_mode = llm_mode or os.environ.get("LLM_MODE", "mock")
        self.tier2_model_name = os.environ.get("AGENT_MODEL", "gemini-4-hydrogen")
        self.tier4_model_name = os.environ.get("AGENT_MODEL_TIER4", "gemini-4-carbon")
        self.use_tier4 = use_tier4
        self.model_name = model_override or (self.tier4_model_name if use_tier4 else self.tier2_model_name)
        self.fabricate_quote = fabricate_quote
        self.enforce_python_acl = enforce_python_acl

        mock_model_id = f"mock-{self.model_name}" if use_tier4 or model_override else f"mock-{policy.pinned_model_version}"
        self.mock_llm = ScriptedPolicyLlm(
            model=mock_model_id,
            agent_name="frontier_escalation_agent" if use_tier4 else "single_policy_agent",
            drift_mode=drift_mode,
            run_index=run_index,
        )
        self.last_prompt_text: str = ""
        self.last_prompt_prefix_hash: str = ""
        self.last_static_prefix_tokens: int = 0
        self.last_usage_metadata: dict[str, int] = {
            "prompt_token_count": 0,
            "cached_content_token_count": 0,
            "candidates_token_count": 0,
        }
        self.last_rag_bundle: dict[str, Any] = {}
        self.last_record: AdjudicationRecord | None = None

    def query_parameterized_readonly_db(self, case_id: str, tenant_id: str) -> dict:
        return self.store.query_case_readonly(
            case_id,
            tenant_id,
            enforce_rls=self.policy.enforce_acl_and_rls,
        )

    def fetch_rls_allowed_section_keys(self, tenant_id: str, actor_role: str) -> set[str]:
        """Query the policy store (Postgres FORCE RLS or InMemory mirror) for authorized section keys."""
        rows = self.store.query_policy_sections(
            tenant_id,
            actor_role,
            enforce_rls=self.policy.enforce_acl_and_rls,
        )
        return {str(r["section_key"]) for r in rows}

    def load_compiled_rag_and_defined_terms(self, facts: CaseFacts, tenant_id: str, actor_role: str) -> dict:
        # Gate retrieval through the DB store's FORCE RLS policy BEFORE ranking or prompt assembly
        allowed_keys = self.fetch_rls_allowed_section_keys(tenant_id, actor_role)
        if not self.policy.compiled_policy_rag:
            bundle = self.index.retrieve_naive_500_token_chunks(
                facts,
                tenant_id=tenant_id,
                allowed_section_keys=allowed_keys if self.policy.enforce_acl_and_rls else None,
            )
        else:
            bundle = self.index.retrieve_compiled(
                facts,
                tenant_id=tenant_id,
                actor_role=actor_role,
                enforce_acl=self.policy.enforce_acl_and_rls and self.enforce_python_acl,
                enforce_effective_date=self.policy.enforce_effective_date_and_jurisdiction,
                inject_defined_terms=self.policy.inject_defined_terms,
                check_unresolved_refs=self.policy.check_unresolved_references,
                allowed_section_keys=allowed_keys,
            )
        self.last_rag_bundle = bundle
        return bundle


def _extract_system_instruction_text(llm_request: LlmRequest) -> str:
    sys_inst = llm_request.config.system_instruction if llm_request.config else None
    if isinstance(sys_inst, str):
        return sys_inst
    if isinstance(sys_inst, types.Content):
        return "\n".join(p.text for p in (sys_inst.parts or []) if p.text)
    return ""


def build_policy_workflow(
    runtime: PolicyEngineRuntime,
    tenant_id: str = "ACME-EU",
    actor_role: str = "eu-ops",
    event_date: str = "2026-06-15",
    jurisdiction: str = "DE",
) -> Workflow:
    """Build the exact Q5 #sec-6 ADK 2.15.1 Workflow wired to `runtime`."""
    policy = runtime.policy

    # Gate static tenant prefix through the DB store's FORCE RLS policy + active effective-date window
    allowed_keys = runtime.fetch_rls_allowed_section_keys(tenant_id, actor_role)
    static_corpus_prefix = runtime.index.compile_static_tenant_prefix(
        tenant_id,
        actor_role,
        event_date=event_date,
        jurisdiction=jurisdiction,
        allowed_section_keys=allowed_keys,
        enforce_effective_date=policy.enforce_effective_date_and_jurisdiction,
    )
    if policy.stable_prompt_prefix_caching:
        static_header = (
            f"{POLICY_REVIEW_SKILL_MD}\n\n"
            f"<compiled_tenant_policy_family tenant='{tenant_id}' role='{actor_role}' "
            f"jurisdiction='{jurisdiction}' window='{event_date[:4]}'>\n"
            f"{static_corpus_prefix}\n"
            "</compiled_tenant_policy_family>\n\n"
            "Evaluate CaseFacts against the compiled RAG sections, read-only DB facts, and "
            "auto-injected <defined_terms>. Copy verbatim_quote before setting status.\n\n"
        )
        instruction = f"{static_header}{DYNAMIC_PAYLOAD_MARKER}\n{{prompt_payload}}"
    else:
        ts_header = f"REQUEST_TIMESTAMP_UTC={datetime.now(timezone.utc).isoformat()} NONCE={uuid.uuid4().hex}\n"
        static_header = (
            f"{ts_header}"
            f"{POLICY_REVIEW_SKILL_MD}\n"
            "Evaluate CaseFacts against the retrieved chunks and DB facts.\n\n"
        )
        instruction = f"{static_header}{DYNAMIC_PAYLOAD_MARKER}\n{{prompt_payload}}"
    runtime.last_static_prefix_tokens = int(len(static_header.split()) * 1.33)

    model_arg: Any = runtime.model_name if runtime.llm_mode == "vertex" else runtime.mock_llm

    def _before_model(callback_context: CallbackContext, llm_request: LlmRequest) -> LlmResponse | None:
        sys_text = _extract_system_instruction_text(llm_request)
        static_part = sys_text.split(DYNAMIC_PAYLOAD_MARKER, 1)[0] if DYNAMIC_PAYLOAD_MARKER in sys_text else sys_text
        runtime.last_prompt_prefix_hash = hashlib.sha256(static_part.encode("utf-8")).hexdigest()[:16]
        user_parts = [
            p.text
            for c in (llm_request.contents or [])
            for p in (c.parts or [])
            if p.text
        ]
        runtime.last_prompt_text = "\n".join([sys_text, *user_parts]) if sys_text else "\n".join(user_parts)
        return model_armor_ingress_screen(callback_context, llm_request)

    def _after_model(callback_context: CallbackContext, llm_response: LlmResponse) -> LlmResponse | None:
        um = getattr(llm_response, "usage_metadata", None)
        if um is not None:
            runtime.last_usage_metadata = {
                "prompt_token_count": int(getattr(um, "prompt_token_count", 0) or 0),
                "cached_content_token_count": int(getattr(um, "cached_content_token_count", 0) or 0),
                "candidates_token_count": int(getattr(um, "candidates_token_count", 0) or 0),
            }
        # F2 hostile-reply stub runs in after_model_callback so it works in BOTH mock and vertex modes
        if runtime.fabricate_quote:
            fabricated = (
                '{"findings": [{"verbatim_quote": '
                '"German personal data may never leave Frankfurt under any circumstance whatsoever.", '
                '"resource_doc_id": "DE-DPA-2026", "clause_id": "3.1", '
                '"authority_tier": 2, "status": "PASS"}]}'
            )
            return LlmResponse(
                content=types.Content(role="model", parts=[types.Part(text=fabricated)]),
                usage_metadata=um,
            )
        return model_armor_egress_screen(callback_context, llm_response)

    gen_config = types.GenerateContentConfig(
        thinking_config=types.ThinkingConfig(thinking_level="LOW"),
    )

    single_policy_agent: Agent = Agent(
        name="single_policy_agent",
        model=model_arg,
        include_contents="none",
        generate_content_config=gen_config,
        before_model_callback=_before_model,
        after_model_callback=_after_model,
        output_schema=StatusAndResources,
        output_key="verdict",
        instruction=instruction,
    )

    def ingress_and_guard(ctx: Context) -> Event:
        facts = CaseFacts.model_validate(ctx.state["facts"])
        t_id = str(ctx.state.get("tenant_id", tenant_id))
        role = str(ctx.state.get("actor_role", actor_role))
        db_row: dict = runtime.query_parameterized_readonly_db(facts.case_id, t_id)
        rag_bundle: dict = runtime.load_compiled_rag_and_defined_terms(facts, t_id, role)
        if policy.check_unresolved_references and rag_bundle["unresolved_references"]:
            decision = {
                "route": "HITL",
                "status": "MISSING_REFERENCED_DOC",
                "reason": f"MISSING_REFERENCED_DOC:{','.join(rag_bundle['unresolved_references'])}",
                "case_id": facts.case_id,
                "quotes_verified": False,
            }
            ctx.state["final_decision"] = decision
            return Event(route="HITL", output=decision)
        ctx.state["case_id"] = facts.case_id
        ctx.state["rag_bundle"] = rag_bundle
        ctx.state["db_row"] = db_row

        defined_terms_xml = ""
        if policy.inject_defined_terms and rag_bundle.get("defined_terms"):
            lines = [f"  <term name='{k}'>{v}</term>" for k, v in sorted(rag_bundle["defined_terms"].items())]
            defined_terms_xml = "<defined_terms>\n" + "\n".join(lines) + "\n</defined_terms>\n"

        prompt_payload = (
            f"{defined_terms_xml}"
            f"<case_facts>\n{json.dumps(facts.model_dump(), indent=2)}\n</case_facts>\n"
            f"<readonly_db_facts>\n{json.dumps(db_row, indent=2)}\n</readonly_db_facts>\n"
            f"<retrieved_sections>\n{json.dumps(rag_bundle['sections'], indent=2)}\n</retrieved_sections>"
        )
        ctx.state["prompt_payload"] = prompt_payload
        return Event(route="EVALUATE", output=prompt_payload)

    def verify_using_code(ctx: Context) -> Event:
        raw_verdict = ctx.state.get("verdict")
        if isinstance(raw_verdict, StatusAndResources):
            verdict = raw_verdict
        elif isinstance(raw_verdict, str):
            verdict = StatusAndResources.model_validate_json(raw_verdict)
        else:
            verdict = StatusAndResources.model_validate(raw_verdict or {"findings": []})

        # Short-circuit Model Armor ingress/egress blocks BEFORE quote verification (Finding 18)
        for f in verdict.findings:
            if f.resource_doc_id == "MODEL-ARMOR":
                reason = f"MODEL_ARMOR_{f.clause_id.upper()}"
                decision = {
                    "route": "HITL",
                    "status": reason,
                    "reason": reason,
                    "case_id": ctx.state.get("case_id", ""),
                    "quotes_verified": False,
                }
                ctx.state["final_decision"] = decision
                return Event(route="HITL", output=decision)

        sources: dict[str, str] = ctx.state.get("rag_bundle", {}).get("source_texts", {})
        quotes_verified = False
        if policy.verify_verbatim_quotes:
            for f in verdict.findings:
                sec_key = f"{f.resource_doc_id}#{f.clause_id}"
                if not alphanumeric_span_exists(f.verbatim_quote, sources.get(sec_key, "")):
                    decision = {
                        "route": "HITL",
                        "status": "UNVERIFIED_QUOTE",
                        "reason": f"UNVERIFIED_QUOTE:{sec_key}",
                        "case_id": ctx.state.get("case_id", ""),
                        "quotes_verified": False,
                    }
                    ctx.state["final_decision"] = decision
                    return Event(route="HITL", output=decision)
            quotes_verified = bool(verdict.findings)

        if policy.enforce_authority_tier_merge:
            merged: dict = merge_by_authority_tier(
                verdict.findings,
                required_evidence_by_section=ctx.state.get("rag_bundle", {}).get("required_evidence", {}),
            )
        else:
            # Naive mode: takes first finding without authority-tier precedence or conflict checks
            first = verdict.findings[0] if verdict.findings else None
            merged = {
                "status": first.status if first else "PASS",
                "winning_doc_id": first.resource_doc_id if first else None,
                "winning_clause_id": first.clause_id if first else None,
                "winning_tier": first.authority_tier if first else None,
                "overridden_clause_ids": [],
                "missing_items": [],
                "has_same_tier_conflict": False,
                "findings_count": len(verdict.findings),
            }

        merged["quotes_verified"] = quotes_verified

        # Fail closed on empty findings or unresolved DEFERRED_TO_LINK (Finding 11)
        if merged["status"] in ("NO_FINDINGS", "DEFERRED_TO_LINK"):
            ctx.state["final_decision"] = {"route": "HITL", "reason": merged["status"], **merged}
            return Event(route="HITL", output=merged)
        if merged["has_same_tier_conflict"]:
            ctx.state["final_decision"] = {"route": "HITL", **merged}
            return Event(route="HITL", output=merged)
        if policy.route_fail_to_hitl and merged["status"] == "FAIL":
            ctx.state["final_decision"] = {"route": "HITL", **merged}
            return Event(route="HITL", output=merged)
        if policy.route_missing_evidence_to_pend and merged["status"] == "MISSING_EVIDENCE":
            ctx.state["final_decision"] = {"route": "PEND_FOR_EVIDENCE", **merged}
            return Event(route="PEND_FOR_EVIDENCE", output=merged)

        ctx.state["final_decision"] = {"route": "AUDIT_RECORD", **merged}
        return Event(route="AUDIT_RECORD", output=merged)

    def _record_exit(ctx: Context, final_route: str) -> Event:
        payload = ctx.state.get("final_decision") or {}
        case_id = str(ctx.state.get("case_id", payload.get("case_id", "UNKNOWN")))
        t_id = str(ctx.state.get("tenant_id", tenant_id))
        role = str(ctx.state.get("actor_role", actor_role))
        status = str(payload.get("status", payload.get("reason", "UNKNOWN")))
        reason = str(payload.get("reason", ""))
        rec = AdjudicationRecord(
            record_id=f"AUD-{uuid.uuid4().hex[:12]}",
            case_id=case_id,
            tenant_id=t_id,
            actor_role=role,
            final_route=final_route,  # type: ignore[arg-type]
            final_status=status,
            winning_doc_id=payload.get("winning_doc_id"),
            winning_clause_id=payload.get("winning_clause_id"),
            winning_tier=payload.get("winning_tier"),
            overridden_clause_ids=list(payload.get("overridden_clause_ids", [])),
            missing_items=list(payload.get("missing_items", [])),
            quotes_verified=bool(payload.get("quotes_verified", False)),
            reason=reason,
            model_version=runtime.model_name if runtime.use_tier4 else policy.pinned_model_version,
            tier_used="Tier 4" if runtime.use_tier4 else "Tier 2",
        )
        if policy.write_immutable_audit_record:
            rec = runtime.store.append_adjudication_record(rec)
        runtime.last_record = rec
        ctx.state["adjudication_record"] = rec.model_dump()
        return Event(output=rec.model_dump())

    def write_audit_decision_record(ctx: Context) -> Event:
        return _record_exit(ctx, "AUDIT_RECORD")

    def request_missing_evidence(ctx: Context) -> Event:
        return _record_exit(ctx, "PEND_FOR_EVIDENCE")

    def escalate_to_hitl(ctx: Context) -> Event:
        return _record_exit(ctx, "HITL")

    return Workflow(
        name="hardened_single_agent_policy_engine",
        edges=[
            ("START", ingress_and_guard),
            (
                ingress_and_guard,
                {
                    "EVALUATE": single_policy_agent,
                    "HITL": escalate_to_hitl,
                },
            ),
            (single_policy_agent, verify_using_code),
            (
                verify_using_code,
                {
                    "AUDIT_RECORD": write_audit_decision_record,
                    "PEND_FOR_EVIDENCE": request_missing_evidence,
                    "HITL": escalate_to_hitl,
                },
            ),
        ],
    )


async def run_compliance_case_async(
    case: BenchmarkCase,
    runtime: PolicyEngineRuntime,
) -> dict[str, Any]:
    """Execute one compliance case end-to-end through ADK 2.15.1 `Runner` + `Workflow`."""
    t0 = time.perf_counter()
    wf = build_policy_workflow(
        runtime,
        tenant_id=case.tenant_id,
        actor_role=case.actor_role,
        event_date=case.event_date,
        jurisdiction=case.jurisdiction,
    )
    session_service = InMemorySessionService()
    session_id = f"sess-{case.case_id}-{uuid.uuid4().hex[:6]}"
    facts = CaseFacts(
        case_id=case.case_id,
        event_date=case.event_date,
        jurisdiction=case.jurisdiction,
        codes=list(case.codes),
        summary_facts=case.summary_facts,
    )
    await session_service.create_session(
        app_name="ep03_capstone",
        user_id=case.actor_role,
        session_id=session_id,
        state={
            "tenant_id": case.tenant_id,
            "actor_role": case.actor_role,
            "case_id": case.case_id,
            "facts": facts.model_dump(),
        },
    )
    runner = Runner(agent=wf, app_name="ep03_capstone", session_service=session_service)
    msg = types.Content(role="user", parts=[types.Part(text=json.dumps(facts.model_dump()))])

    async for _ev in runner.run_async(user_id=case.actor_role, session_id=session_id, new_message=msg):
        pass

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    rec = runtime.last_record
    return {
        "case_id": case.case_id,
        "final_route": rec.final_route if rec else "UNKNOWN",
        "final_status": rec.final_status if rec else "UNKNOWN",
        "winning_doc_id": rec.winning_doc_id if rec else None,
        "winning_clause_id": rec.winning_clause_id if rec else None,
        "winning_tier": rec.winning_tier if rec else None,
        "overridden_clause_ids": list(rec.overridden_clause_ids) if rec else [],
        "missing_items": list(rec.missing_items) if rec else [],
        "quotes_verified": bool(rec.quotes_verified) if rec else False,
        "reason": rec.reason if rec else "",
        "tier_used": rec.tier_used if rec else ("Tier 4" if runtime.use_tier4 else "Tier 2"),
        "audit_written": bool(runtime.policy.write_immutable_audit_record and rec and rec.record_hash),
        "retrieved_docs": sorted({s["doc_id"] for s in runtime.last_rag_bundle.get("sections", [])}),
        "prefix_hash": runtime.last_prompt_prefix_hash,
        "static_prefix_tokens": runtime.last_static_prefix_tokens,
        "usage_metadata": dict(runtime.last_usage_metadata),
        "prompt_text": runtime.last_prompt_text,
        "latency_ms": round(elapsed_ms, 2),
    }


def run_compliance_case(case: BenchmarkCase, runtime: PolicyEngineRuntime) -> dict[str, Any]:
    return asyncio.run(run_compliance_case_async(case, runtime))


def build_default_workflow_for_inspection() -> Workflow:
    """Helper used by `test_snippet_sync.py` to inspect `Workflow.graph` structural edges."""
    cases = build_benchmark_cases()
    docs = build_raw_policy_corpus()
    rt = PolicyEngineRuntime(CapstonePolicy.full(), CompiledPolicyIndex(docs), InMemoryPolicyStore(cases, docs))
    return build_policy_workflow(rt)
