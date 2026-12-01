"""Verifies that Episode 02 `#appendix-adk` builds against installed ADK and matches workflow.py structurally."""

from __future__ import annotations

import html as html_lib
import re
from pathlib import Path

from services.worker import contracts, workflow as lab_workflow

LAB_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = LAB_ROOT.parent
EPISODE_HTML = REPO_ROOT / "ep02_designing_agentic_systems.html"


def _extract_appendix_adk(page: str) -> str:
    idx = page.index('id="appendix-adk"')
    match = re.search(r"<pre[^>]*>(.*?)</pre>", page[idx:], flags=re.S)
    assert match is not None, "Missing <pre> block under #appendix-adk"
    return html_lib.unescape(re.sub(r"<[^>]+>", "", match.group(1)))


def _node_names(wf) -> set[str]:
    names: set[str] = set()
    for edge in wf.edges:
        src, dst = edge
        if src != "START":
            names.add(getattr(src, "name", getattr(src, "__name__", str(src))))
        if isinstance(dst, dict):
            for target in dst.values():
                names.add(getattr(target, "name", getattr(target, "__name__", str(target))))
        else:
            names.add(getattr(dst, "name", getattr(dst, "__name__", str(dst))))
    return names


def test_episode02_appendix_adk_builds_and_matches_workflow_graph(monkeypatch) -> None:
    monkeypatch.setenv("AGENT_MODEL", "gemini-4-hydrogen")
    page = EPISODE_HTML.read_text(encoding="utf-8")
    source = _extract_appendix_adk(page)

    stubs: dict[str, object] = {
        "IntakeContract": contracts.IntakeContract,
        "ProposalContract": contracts.ProposalContract,
        "FeedbackContract": contracts.FeedbackContract,
        "VerifiedContract": contracts.VerifiedContract,
        "enforce_step_budget": lab_workflow.enforce_step_budget,
        "violates_policy_bounds": lab_workflow.violates_policy_bounds,
        "fresh_sandbox": lab_workflow.fresh_sandbox,
        "search_store": lab_workflow.search_store,
        "read_by_pointer": lab_workflow.read_by_pointer,
        "search_approved_cases": lab_workflow.search_approved_cases,
        "stage_proposal": lab_workflow.stage_proposal,
        "run_checks": lab_workflow.run_checks,
        "guard_node": lab_workflow.guard_node,
        "park_node": lab_workflow.park_node,
        "skip_node": lab_workflow.skip_node,
        "escalate_node": lab_workflow.escalate_node,
        "route_intake": lab_workflow.route_intake,
        "commit_external_write": lab_workflow.commit_external_write,
    }
    ns: dict[str, object] = dict(stubs)
    exec(compile(source, "ep02_appendix_adk.py", "exec"), ns)  # noqa: S102 - trusted repo content

    appendix_wf = ns["agentic_workflow"]
    assert appendix_wf.name == lab_workflow.agentic_workflow.name
    assert _node_names(appendix_wf) == _node_names(lab_workflow.agentic_workflow)
    assert len(appendix_wf.edges) == len(lab_workflow.agentic_workflow.edges)
