"""Q1 Layer F golden-set evaluator computing exact `pass^3` across all 30 benchmark cases (90 runs).

Exits 0 when `pass^3 >= min_pass_pow_k` (default 0.90) and exits 1 when `--inject-drift`
or a regression breaks the consistency gate so CI fails closed.
"""

from __future__ import annotations

import argparse
import json
import sys

from config.policy import CapstonePolicy
from src.compiler import CompiledPolicyIndex
from src.corpus import build_benchmark_cases, build_raw_policy_corpus
from src.db.store import InMemoryPolicyStore
from src.tier_router import run_tiered_economics_benchmark, tier0_deterministic_fast_path
from src.workflow import PolicyEngineRuntime, run_compliance_case


def run_pass_pow_k_eval(
    *,
    k: int = 3,
    inject_drift: bool = False,
    min_pass_pow_k: float = 0.90,
) -> dict:
    cases = build_benchmark_cases()
    docs = build_raw_policy_corpus()
    index = CompiledPolicyIndex(docs)
    store = InMemoryPolicyStore(cases, docs)
    policy = CapstonePolicy.full()

    consistent_all_k = 0
    passed_any_k = 0
    regressed_cases: list[dict] = []

    for case in cases:
        outcomes: list[bool] = []
        observed_per_run: list[list[str]] = []
        for run_idx in range(k):
            fast = tier0_deterministic_fast_path(case)
            if fast is not None:
                obs = [fast["final_route"], fast["final_status"]]
                ok = fast["final_route"] == case.expected_route and fast["final_status"] == case.expected_status
            else:
                rt = PolicyEngineRuntime(policy, index, store, drift_mode=inject_drift, run_index=run_idx)
                res = run_compliance_case(case, rt)
                obs = [res["final_route"], res["final_status"]]
                ok = res["final_route"] == case.expected_route and res["final_status"] == case.expected_status
            outcomes.append(ok)
            observed_per_run.append(obs)
        if all(outcomes):
            consistent_all_k += 1
        else:
            regressed_cases.append(
                {
                    "case_id": case.case_id,
                    "expected": [case.expected_route, case.expected_status],
                    "observed_per_run": observed_per_run,
                }
            )
        if any(outcomes):
            passed_any_k += 1

    total = len(cases)
    pass_pow_k = round(consistent_all_k / max(1, total), 4)
    pass_at_k = round(passed_any_k / max(1, total), 4)

    # Also compute Q2 tiered vs single-tier economics on the same 30 cases x k runs
    tiered = run_tiered_economics_benchmark(
        cases, index, InMemoryPolicyStore(cases, docs), policy=policy, k=k, enable_tier_cascade=True
    )
    single = run_tiered_economics_benchmark(
        cases, index, InMemoryPolicyStore(cases, docs), policy=policy, k=k, enable_tier_cascade=False
    )

    return {
        "total_cases": total,
        "k": k,
        "total_runs": total * k,
        "model_version": "unpinned-drifted-v2" if inject_drift else policy.pinned_model_version,
        "pass_pow_k": pass_pow_k,
        "pass_at_k": pass_at_k,
        "min_pass_pow_k": min_pass_pow_k,
        "gate_passed": pass_pow_k >= min_pass_pow_k,
        "regressed_cases": regressed_cases,
        "single_tier_cost_per_1k_usd": single.cost_per_1k_requests_usd,
        "tiered_cost_per_1k_usd": tiered.cost_per_1k_requests_usd,
        "tiered_p95_latency_ms": tiered.p95_latency_ms,
        "p95_caveat": tiered.p95_caveat,
        "pricing_note": tiered.pricing_note,
        "tier0_share": tiered.tier0_share,
        "tier2_share": tiered.tier2_share,
        "tier4_escalation_rate": tiered.tier4_escalation_rate,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Episode 03 Capstone pass^3 consistency gate")
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument("--inject-drift", action="store_true")
    parser.add_argument("--min-pass-pow-k", type=float, default=0.90)
    args = parser.parse_args()

    summary = run_pass_pow_k_eval(
        k=args.k,
        inject_drift=args.inject_drift,
        min_pass_pow_k=args.min_pass_pow_k,
    )
    print(json.dumps(summary, indent=2))
    return 0 if summary["gate_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
