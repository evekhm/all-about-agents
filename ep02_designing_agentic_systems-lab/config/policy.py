"""Composable control flags and cumulative lab profiles for Episode 02 Chaos Lab.

Mirrors Episode 01's LayerPolicy pattern: each step flips on one deterministic
control without creating sprawling `if profile == ...` branches in workers.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ControlPolicy:
    """Feature flags corresponding to Episode 02 Blocks 1–4 (Q1–Q11)."""

    # Block 1 · Boundary (Q1–Q3)
    verify_webhook_hmac: bool = False
    pointer_only_intake: bool = False
    async_durable_queue: bool = False
    ack_at_terminal_exit: bool = False
    enforce_step_and_token_budget: bool = False

    # Block 2 · Control Plane (Q4–Q6)
    dedupe_lock: bool = False
    storm_breaker: bool = False
    kill_switch: bool = False
    expiring_lease_and_heartbeat: bool = False
    fencing_token_check: bool = False

    # Block 3 · Workflow (Q7–Q9)
    dual_llm_quarantine: bool = False
    route_intake_abstain: bool = False
    clean_room_verifier: bool = False
    policy_bounds_check: bool = False

    # Block 4 · Safeguards (Q10–Q11)
    isolated_sandbox: bool = False
    branch_scoped_pr_token: bool = False
    draft_pr_only: bool = False

    # Timing & budget constants (scaled by TIME_SCALE in tests)
    lease_ttl_seconds: float = 120.0
    heartbeat_interval_seconds: float = 30.0
    storm_window_seconds: float = 300.0
    storm_repo_threshold: int = 5
    max_delivery_attempts: int = 5
    max_tool_steps: int = 8
    max_tokens_per_case: int = 25_000
    agent_timeout_seconds: float = 90.0
    max_verify_attempts: int = 3

    def scaled(self, time_scale: float) -> ControlPolicy:
        """Return a copy with durations scaled by `time_scale` for fast CI tests."""
        if time_scale == 1.0:
            return self
        data = asdict(self)
        data["lease_ttl_seconds"] = max(1.0, self.lease_ttl_seconds * time_scale)
        data["heartbeat_interval_seconds"] = max(0.3, self.heartbeat_interval_seconds * time_scale)
        data["storm_window_seconds"] = max(2.0, self.storm_window_seconds * time_scale)
        data["agent_timeout_seconds"] = max(2.0, self.agent_timeout_seconds * time_scale)
        return ControlPolicy(**data)


PROFILES: dict[str, ControlPolicy] = {
    "naive": ControlPolicy(),
    "step2_boundary": ControlPolicy(
        verify_webhook_hmac=True,
        pointer_only_intake=True,
        async_durable_queue=True,
        ack_at_terminal_exit=True,
    ),
    "step3_budget": ControlPolicy(
        verify_webhook_hmac=True,
        pointer_only_intake=True,
        async_durable_queue=True,
        ack_at_terminal_exit=True,
        enforce_step_and_token_budget=True,
    ),
    "step4_dedupe": ControlPolicy(
        verify_webhook_hmac=True,
        pointer_only_intake=True,
        async_durable_queue=True,
        ack_at_terminal_exit=True,
        enforce_step_and_token_budget=True,
        dedupe_lock=True,
    ),
    "step5_storm": ControlPolicy(
        verify_webhook_hmac=True,
        pointer_only_intake=True,
        async_durable_queue=True,
        ack_at_terminal_exit=True,
        enforce_step_and_token_budget=True,
        dedupe_lock=True,
        storm_breaker=True,
    ),
    "step6_killswitch": ControlPolicy(
        verify_webhook_hmac=True,
        pointer_only_intake=True,
        async_durable_queue=True,
        ack_at_terminal_exit=True,
        enforce_step_and_token_budget=True,
        dedupe_lock=True,
        storm_breaker=True,
        kill_switch=True,
    ),
    "step7_fencing": ControlPolicy(
        verify_webhook_hmac=True,
        pointer_only_intake=True,
        async_durable_queue=True,
        ack_at_terminal_exit=True,
        enforce_step_and_token_budget=True,
        dedupe_lock=True,
        storm_breaker=True,
        kill_switch=True,
        expiring_lease_and_heartbeat=True,
        fencing_token_check=True,
    ),
    "step8_dual_llm": ControlPolicy(
        verify_webhook_hmac=True,
        pointer_only_intake=True,
        async_durable_queue=True,
        ack_at_terminal_exit=True,
        enforce_step_and_token_budget=True,
        dedupe_lock=True,
        storm_breaker=True,
        kill_switch=True,
        expiring_lease_and_heartbeat=True,
        fencing_token_check=True,
        dual_llm_quarantine=True,
        route_intake_abstain=True,
    ),
    "step9_verifier": ControlPolicy(
        verify_webhook_hmac=True,
        pointer_only_intake=True,
        async_durable_queue=True,
        ack_at_terminal_exit=True,
        enforce_step_and_token_budget=True,
        dedupe_lock=True,
        storm_breaker=True,
        kill_switch=True,
        expiring_lease_and_heartbeat=True,
        fencing_token_check=True,
        dual_llm_quarantine=True,
        route_intake_abstain=True,
        clean_room_verifier=True,
        policy_bounds_check=True,
        branch_scoped_pr_token=True,
        draft_pr_only=True,
    ),
    "full": ControlPolicy(
        verify_webhook_hmac=True,
        pointer_only_intake=True,
        async_durable_queue=True,
        ack_at_terminal_exit=True,
        enforce_step_and_token_budget=True,
        dedupe_lock=True,
        storm_breaker=True,
        kill_switch=True,
        expiring_lease_and_heartbeat=True,
        fencing_token_check=True,
        dual_llm_quarantine=True,
        route_intake_abstain=True,
        clean_room_verifier=True,
        policy_bounds_check=True,
        isolated_sandbox=True,
        branch_scoped_pr_token=True,
        draft_pr_only=True,
    ),
}


def get_policy(profile_name: str, time_scale: float = 1.0) -> ControlPolicy:
    """Resolve a named cumulative profile and apply `time_scale`."""
    if profile_name not in PROFILES:
        valid = ", ".join(sorted(PROFILES))
        raise ValueError(f"Unknown profile {profile_name!r}. Valid profiles: {valid}")
    return PROFILES[profile_name].scaled(time_scale)
