"""Live snippet-sync test: parses and executes Episode 03 Q5 #sec-6 from HTML and asserts structural parity.

Intentional plan §7 delta:
  - Q5's published article snippet specifies `model="gemini-3.8-flash"`; the Capstone lab uses
    `AGENT_MODEL=gemini-4-hydrogen` per the locked Gemini 4 lab decision. All workflow nodes,
    routing edges, route labels, root `skills/policy_review/SKILL.md` path, and Pydantic contract
    fields must match the published `#sec-6` snippet identically.
"""

from __future__ import annotations

import html
import os
import re
from pathlib import Path
from typing import Any

from src.contracts import CaseFacts, ClauseFinding, StatusAndResources
from src.workflow import build_default_workflow_for_inspection

LAB_ROOT = Path(__file__).resolve().parents[1]
Q5_HTML_PATH = LAB_ROOT.parent / "ep03_q5_domain_specific_agent.html"


def _extract_q5_sec6_snippet() -> str:
    raw_html = Q5_HTML_PATH.read_text(encoding="utf-8")
    idx = raw_html.index('id="sec-6"')
    m = re.search(r"<pre[^>]*>(.*?)</pre>", raw_html[idx : idx + 20000], re.S)
    assert m is not None, "Could not locate <pre> code block under id='sec-6' in ep03_q5_domain_specific_agent.html"
    return html.unescape(re.sub(r"<[^>]+>", "", m.group(1)))


def _extract_edges_with_routes(wf: Any) -> set[tuple[str, str, str]]:
    """Extract {(src_name, route_label_or_empty, dst_name)} from an ADK Workflow."""
    edges: set[tuple[str, str, str]] = set()
    for src, dst in wf.edges:
        src_name = src if isinstance(src, str) else getattr(src, "__name__", getattr(src, "name", str(src)))
        if isinstance(dst, dict):
            for route, target in dst.items():
                dst_name = getattr(target, "__name__", getattr(target, "name", str(target)))
                edges.add((src_name, str(route), dst_name))
        else:
            dst_name = getattr(dst, "__name__", getattr(dst, "name", str(dst)))
            edges.add((src_name, "", dst_name))
    return edges


def _exec_q5_sec6_snippet() -> dict[str, Any]:
    """Execute the published Q5 #sec-6 snippet verbatim from `LAB_ROOT` with explicit runtime stubs."""
    code = _extract_q5_sec6_snippet()

    def _noop_cb(*_args: Any, **_kwargs: Any) -> None:
        return None

    def _noop_node(_ctx: Any) -> Any:
        return None

    def write_audit_decision_record(ctx: Any) -> Any:
        return _noop_node(ctx)

    def request_missing_evidence(ctx: Any) -> Any:
        return _noop_node(ctx)

    def escalate_to_hitl(ctx: Any) -> Any:
        return _noop_node(ctx)

    namespace: dict[str, Any] = {
        "model_armor_ingress_screen": _noop_cb,
        "model_armor_egress_screen": _noop_cb,
        "query_parameterized_readonly_db": lambda _cid: {},
        "load_compiled_rag_and_defined_terms": lambda _f: {"unresolved_references": [], "source_texts": {}},
        "alphanumeric_span_exists": lambda _q, _s: True,
        "merge_by_authority_tier": lambda _f: {"status": "PASS", "has_same_tier_conflict": False},
        "write_audit_decision_record": write_audit_decision_record,
        "request_missing_evidence": request_missing_evidence,
        "escalate_to_hitl": escalate_to_hitl,
    }
    prev_cwd = Path.cwd()
    try:
        os.chdir(LAB_ROOT)
        exec(compile(code, str(Q5_HTML_PATH), "exec"), namespace)
    finally:
        os.chdir(prev_cwd)
    return namespace


def test_root_skill_path_matches_q5_snippet_verbatim() -> None:
    ns = _exec_q5_sec6_snippet()
    skill_path = LAB_ROOT / "skills" / "policy_review" / "SKILL.md"
    assert skill_path.is_file()
    assert ns["POLICY_REVIEW_SKILL_MD"] == skill_path.read_text(encoding="utf-8")


def test_workflow_graph_matches_q5_sec6_nodes_and_edges() -> None:
    ns = _exec_q5_sec6_snippet()
    published_wf = ns["policy_workflow"]
    lab_wf = build_default_workflow_for_inspection()

    assert lab_wf.name == published_wf.name
    published_edges = _extract_edges_with_routes(published_wf)
    lab_edges = _extract_edges_with_routes(lab_wf)
    assert lab_edges == published_edges, f"Edge drift vs Q5 #sec-6: {lab_edges} != {published_edges}"


def test_contract_fields_match_q5_sec6() -> None:
    ns = _exec_q5_sec6_snippet()
    assert set(CaseFacts.model_fields) == set(ns["CaseFacts"].model_fields)
    assert set(ClauseFinding.model_fields) == set(ns["ClauseFinding"].model_fields)
    assert set(StatusAndResources.model_fields) == set(ns["StatusAndResources"].model_fields)
