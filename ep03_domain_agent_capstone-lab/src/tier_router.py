"""Q2 Tier 0 -> Tier 2 -> Tier 4 routing cascade and Q4 Table 1 usage-metadata cost calculator."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass

from config.policy import CapstonePolicy
from src.compiler import CompiledPolicyIndex
from src.contracts import AdjudicationRecord
from src.corpus import BenchmarkCase
from src.db.store import InMemoryPolicyStore, PostgresPolicyStore
from src.mock_llm import ScriptedPolicyLlm
from src.workflow import PolicyEngineRuntime, run_compliance_case


# Dated pricing table (USD per 1M tokens, Nov 24, 2026):
# - Gemini 4 Hydrogen input ($1.50) & cached input ($0.075, 95% discount, >= 4,096 tokens): Episode 03 Q4 Table 1.
# - Gemini 4 Hydrogen output ($6.00) and Gemini 4 Carbon ($5.00 in / $0.25 cached / $25.00 out):
#   illustrative lab assumptions (not printed in Q2/Q4; Q2 Table 2 cites Gemini 4 Neon at $3/$15 per 1M as mid-tier reference).
PRICING_NOV_2026 = {
    "as_of": "2026-11-24",
    "tier0_cpu_per_request_usd": 0.00001,
    "tier2_hydrogen_in_per_1m": 1.50,
    "tier2_hydrogen_cached_in_per_1m": 0.075,
    "tier2_hydrogen_out_per_1m": 6.00,
    "tier4_carbon_in_per_1m": 5.00,
    "tier4_carbon_cached_in_per_1m": 0.25,
    "tier4_carbon_out_per_1m": 25.00,
}

EEA_REGIONS = {"europe-west1", "europe-west3", "europe-west4", "europe-north1"}
_TIER0_BLOCKLIST_TERMS = ("retention", "purge", "conflict", "schedule", "appendix", "minority", "joint venture")


def tier0_deterministic_fast_path(case: BenchmarkCase) -> dict | None:
    """Q2 Tier 0 deterministic rule router on structured facts ONLY (no fixture label checks).

    Scoped strictly to `ACME-EU` (`DE`/`EU`) domestic EEA-to-EEA `personal_data` transfers with
    >50% ownership and no retention/conflict/schedule terms in `summary_facts`.
    """
    if case.tenant_id != "ACME-EU" or case.jurisdiction not in ("DE", "EU"):
        return None
    src = str(case.db_facts.get("source_region", ""))
    dst = str(case.db_facts.get("target_region", ""))
    pct = int(case.db_facts.get("affiliate_ownership_pct", 100))
    data_class = str(case.db_facts.get("data_class", ""))
    summary_lc = case.summary_facts.lower()
    if any(term in summary_lc for term in _TIER0_BLOCKLIST_TERMS):
        return None
    if (
        src in EEA_REGIONS
        and dst in EEA_REGIONS
        and pct > 50
        and data_class == "personal_data"
    ):
        return {
            "case_id": case.case_id,
            "final_route": "AUDIT_RECORD",
            "final_status": "NOT_APPLICABLE",
            "winning_doc_id": "DE-DPA-2026",
            "winning_clause_id": "3.2",
            "winning_tier": 2,
            "reason": "TIER0_DOMESTIC_EEA_FAST_PATH",
            "tier_used": "Tier 0",
        }
    return None


def compute_cost_from_usage_metadata(tier_used: str, usage_metadata: dict[str, int]) -> float:
    """Compute USD cost directly from LlmResponse.usage_metadata using Q4 Table 1 prices."""
    p = PRICING_NOV_2026
    if tier_used == "Tier 0":
        return float(p["tier0_cpu_per_request_usd"])

    prompt_toks = int(usage_metadata.get("prompt_token_count", 0))
    cached_toks = min(prompt_toks, int(usage_metadata.get("cached_content_token_count", 0)))
    uncached_toks = max(0, prompt_toks - cached_toks)
    out_toks = int(usage_metadata.get("candidates_token_count", 0))

    if tier_used == "Tier 4":
        in_cost = (uncached_toks / 1_000_000.0) * float(p["tier4_carbon_in_per_1m"]) + (
            cached_toks / 1_000_000.0
        ) * float(p["tier4_carbon_cached_in_per_1m"])
        out_cost = (out_toks / 1_000_000.0) * float(p["tier4_carbon_out_per_1m"])
        return in_cost + out_cost

    in_cost = (uncached_toks / 1_000_000.0) * float(p["tier2_hydrogen_in_per_1m"]) + (
        cached_toks / 1_000_000.0
    ) * float(p["tier2_hydrogen_cached_in_per_1m"])
    out_cost = (out_toks / 1_000_000.0) * float(p["tier2_hydrogen_out_per_1m"])
    return in_cost + out_cost


@dataclass(frozen=True)
class TieredBenchmarkSummary:
    mode: str  # "single_tier_frontier" | "tiered_cascade"
    total_runs: int
    accuracy: float
    tier0_share: float
    tier2_share: float
    tier4_escalation_rate: float
    p95_latency_ms: float
    p95_caveat: str
    cost_per_1k_requests_usd: float
    cost_per_resolved_task_usd: float
    pricing_note: str


def run_tiered_economics_benchmark(
    cases: list[BenchmarkCase],
    index: CompiledPolicyIndex,
    store: InMemoryPolicyStore | PostgresPolicyStore,
    *,
    policy: CapstonePolicy | None = None,
    k: int = 3,
    enable_tier_cascade: bool = True,
) -> TieredBenchmarkSummary:
    """Run all 30 cases k times comparing real Tier 4 frontier baseline vs. Q2 Tier 0->2->4 cascade.

    In `tiered_cascade` mode, cases flagged `CONFLICT_ESCALATE` or `FAIL` by Tier 2 (`gemini-4-hydrogen`)
    escalate to a real Tier 4 (`gemini-4-carbon`) agent call before HITL, charging BOTH calls from
    their captured `usage_metadata`.
    """
    active_policy = policy or (CapstonePolicy.full() if enable_tier_cascade else CapstonePolicy(enable_tier_cascade=False))
    ScriptedPolicyLlm.reset_implicit_cache()
    latencies: list[float] = []
    correct = 0
    total_cost = 0.0
    t0_cnt = t2_cnt = t4_cnt = 0

    for run_idx in range(k):
        for case in cases:
            t0 = time.perf_counter()
            if enable_tier_cascade:
                fast = tier0_deterministic_fast_path(case)
                if fast is not None:
                    elapsed_ms = (time.perf_counter() - t0) * 1000.0
                    latencies.append(elapsed_ms)
                    t0_cnt += 1
                    total_cost += compute_cost_from_usage_metadata("Tier 0", {})
                    if active_policy.write_immutable_audit_record:
                        store.append_adjudication_record(
                            AdjudicationRecord(
                                record_id=f"AUD-{uuid.uuid4().hex[:12]}",
                                case_id=case.case_id,
                                tenant_id=case.tenant_id,
                                actor_role=case.actor_role,
                                final_route="AUDIT_RECORD",
                                final_status="NOT_APPLICABLE",
                                winning_doc_id="DE-DPA-2026",
                                winning_clause_id="3.2",
                                winning_tier=2,
                                quotes_verified=True,
                                reason="TIER0_DOMESTIC_EEA_FAST_PATH",
                                model_version="tier0-rule-v1",
                                tier_used="Tier 0",
                            )
                        )
                    if fast["final_route"] == case.expected_route and fast["final_status"] == case.expected_status:
                        correct += 1
                    continue

            if not enable_tier_cascade:
                # Single-tier baseline: actually runs the Tier 4 frontier model (gemini-4-carbon)
                rt_t4 = PolicyEngineRuntime(active_policy, index, store, run_index=run_idx, use_tier4=True)
                res = run_compliance_case(case, rt_t4)
                latencies.append(res["latency_ms"])
                t4_cnt += 1
                total_cost += compute_cost_from_usage_metadata("Tier 4", res["usage_metadata"])
            else:
                # Tier 2 workhorse call (gemini-4-hydrogen)
                rt_t2 = PolicyEngineRuntime(active_policy, index, store, run_index=run_idx, use_tier4=False)
                res = run_compliance_case(case, rt_t2)
                call_latency = res["latency_ms"]
                call_cost = compute_cost_from_usage_metadata("Tier 2", res["usage_metadata"])

                # Escalate complex conflicts / denials to a real Tier 4 frontier agent and charge BOTH calls
                if res["final_status"] in ("CONFLICT_ESCALATE", "FAIL"):
                    rt_t4 = PolicyEngineRuntime(active_policy, index, store, run_index=run_idx, use_tier4=True)
                    res_t4 = run_compliance_case(case, rt_t4)
                    call_latency += res_t4["latency_ms"]
                    call_cost += compute_cost_from_usage_metadata("Tier 4", res_t4["usage_metadata"])
                    res = res_t4
                    t4_cnt += 1
                else:
                    t2_cnt += 1

                latencies.append(call_latency)
                total_cost += call_cost

            if res["final_route"] == case.expected_route and res["final_status"] == case.expected_status:
                correct += 1

    total_runs = len(cases) * k
    p95 = sorted(latencies)[int(0.95 * (len(latencies) - 1))] if latencies else 0.0
    cost_1k = (total_cost / max(1, total_runs)) * 1000.0
    cost_resolved = total_cost / max(1, correct)

    return TieredBenchmarkSummary(
        mode="tiered_cascade" if enable_tier_cascade else "single_tier_frontier",
        total_runs=total_runs,
        accuracy=round(correct / max(1, total_runs), 4),
        tier0_share=round(t0_cnt / max(1, total_runs), 4),
        tier2_share=round(t2_cnt / max(1, total_runs), 4),
        tier4_escalation_rate=round(t4_cnt / max(1, total_runs), 4),
        p95_latency_ms=round(p95, 2),
        p95_caveat=(
            f"{total_runs} mock runs; p95 is estimated from ~{max(1, int(total_runs * 0.05))} tail samples "
            "and reflects local CPU execution timing, not remote Vertex AI network/model latency."
        ),
        cost_per_1k_requests_usd=round(cost_1k, 4),
        cost_per_resolved_task_usd=round(cost_resolved, 6),
        pricing_note=(
            f"Simulated usage_metadata priced with Q4 Table 1 ({PRICING_NOV_2026['as_of']}) Hydrogen input rates "
            "($1.50 / $0.075 cached per 1M) plus illustrative lab assumptions for Hydrogen output ($6.00/1M) "
            "and Carbon ($5.00 / $0.25 cached / $25.00 out per 1M)."
        ),
    )
