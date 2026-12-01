"""Autonomy-tier rollout simulator matching Episode 02 Q11 (B5, G11 & M13).

Reads `golden_gate_passed` from `chaos.replay_eval` when invoked via CLI
so a failing eval gate genuinely blocks promotion out of `shadow`.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass, field
from typing import Literal

from chaos.replay_eval import run_golden_replay

AutonomyTier = Literal["shadow", "draft", "ready_for_review"]
ReviewVerdict = Literal["merge_without_edit", "merge_with_edit", "reject"]


@dataclass
class RolloutState:
    tier: AutonomyTier = "shadow"
    draft_cases: int = 0
    draft_clean_merges: int = 0
    rejections_today: int = 0
    history: list[str] = field(default_factory=list)


def simulate_rollout(
    verdicts_by_day: list[list[ReviewVerdict]],
    golden_gate_passed: bool = True,
    promote_min_cases: int = 50,
    promote_min_clean_rate: float = 0.70,
    demote_daily_rejections: int = 3,
) -> RolloutState:
    state = RolloutState(tier="shadow")
    if golden_gate_passed:
        state.tier = "draft"
        state.history.append("promoted:shadow->draft (golden gate passed)")
    else:
        state.history.append("blocked:shadow (golden gate failed)")
        return state

    for day_idx, verdicts in enumerate(verdicts_by_day, start=1):
        state.rejections_today = 0
        for verdict in verdicts:
            if verdict == "reject":
                state.rejections_today += 1
                if state.rejections_today >= demote_daily_rejections and state.tier != "shadow":
                    prev = state.tier
                    state.tier = "shadow"
                    state.history.append(
                        f"day_{day_idx}:auto_demoted:{prev}->shadow ({state.rejections_today} rejections in 1 day)"
                    )
                    break

            if state.tier == "draft":
                state.draft_cases += 1
                if verdict == "merge_without_edit":
                    state.draft_clean_merges += 1
                if state.draft_cases >= promote_min_cases:
                    rate = state.draft_clean_merges / state.draft_cases
                    if rate >= promote_min_clean_rate:
                        state.tier = "ready_for_review"
                        state.history.append(
                            f"day_{day_idx}:promoted:draft->ready_for_review "
                            f"({state.draft_clean_merges}/{state.draft_cases} = {rate:.0%})"
                        )
    return state


def main() -> None:
    parser = argparse.ArgumentParser(description="Episode 02 Autonomy-Tier Rollout Simulator")
    parser.add_argument("--inject-regression", action="store_true")
    args = parser.parse_args()

    eval_summary = run_golden_replay("full", inject_regression=args.inject_regression, use_docker=False)
    good_day: list[ReviewVerdict] = ["merge_without_edit"] * 8 + ["merge_with_edit"] * 2
    bad_day: list[ReviewVerdict] = ["merge_without_edit", "reject", "reject", "reject"]
    final_state = simulate_rollout([good_day] * 5 + [bad_day], golden_gate_passed=eval_summary.gate_passed)
    print(json.dumps(asdict(final_state), indent=2))


if __name__ == "__main__":
    main()
