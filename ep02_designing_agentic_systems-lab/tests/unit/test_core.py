"""Unit tests for Episode 02 Chaos Lab core contracts, control plane, ADK Runner, chaos scorecard, evals & rollout."""

from __future__ import annotations

import subprocess
import sys
from datetime import datetime, timedelta, timezone

from chaos.replay_eval import run_golden_replay
from chaos.rollout_sim import simulate_rollout
from chaos.scenarios import run_scorecard
from config.policy import get_policy
from services.control_plane.store import InMemoryControlPlane
from services.git_pr_server.app import CreatePRRequest, MockGitPRStore, PushRequest
from services.worker.callbacks import violates_policy_bounds
from services.worker.contracts import FailureEvent, compute_failure_fingerprint


def test_fingerprint_collides_across_commits_and_volatile_details() -> None:
    fp1 = compute_failure_fingerprint(
        "AssertionError",
        "tests/test_payments.py::test_tax_rounding",
        "assert 164 == 165 at payments/tax.py:12 object at 0x7f1a2b3c 2026-12-01T10:00:00Z /tmp/pytest-1/a",
    )
    fp2 = compute_failure_fingerprint(
        "AssertionError",
        "tests/test_payments.py::test_tax_rounding",
        "assert 164 == 165 at payments/tax.py:48 object at 0xdeadbeef 2026-12-01T11:30:00Z /tmp/pytest-9/b",
    )
    fp_other = compute_failure_fingerprint(
        "TypeError",
        "tests/test_payments.py::test_tax_rounding",
        "unsupported operand type(s) for *",
    )
    assert fp1 == fp2
    assert fp1 != fp_other


def test_policy_bounds_blocks_protected_paths_and_test_deletions() -> None:
    assert violates_policy_bounds([".github/workflows/deploy.yml"])
    assert violates_policy_bounds(["CODEOWNERS"])
    assert violates_policy_bounds(["../secrets.txt"])
    assert violates_policy_bounds(["payments/tax.py"], deleted_paths=["tests/test_payments.py"])
    assert not violates_policy_bounds(["payments/tax.py"])


def test_guard_live_lease_acks_and_sweeper_recovers_after_expiry() -> None:
    """Matches Episode 02 December 1, 2026 Update Note: live lease is acked; lease sweeper recovers expired leases."""
    cp = InMemoryControlPlane()
    policy = get_policy("full", time_scale=0.1)
    ev = FailureEvent(
        repo="payments-service",
        commit_sha="abc1234",
        failure_fingerprint="deadbeef12345678",
        log_pointer="logs://payments-service/abc1234/1",
        delivery_id="d1",
    )
    t0 = datetime.now(timezone.utc)
    d1 = cp.evaluate_guard(ev, "worker-a", policy, now=t0)
    assert d1.route == "ANALYZE" and d1.fencing_token == 1

    # Redelivery while lease is live is acked and dropped (row unchanged)
    d_live = cp.evaluate_guard(ev, "worker-b", policy, now=t0 + timedelta(seconds=1))
    assert d_live.route == "SKIP" and d_live.queue_action == "ack"

    # Lease sweeper finds expired row and re-enqueues it so worker-b reclaims with fencing_token=2
    t_expired = t0 + timedelta(seconds=policy.lease_ttl_seconds + 2)
    swept = cp.sweep_expired_leases(now=t_expired)
    assert len(swept) == 1 and swept[0].trigger_source == "sweeper"

    d2 = cp.evaluate_guard(swept[0], "worker-b", policy, now=t_expired)
    assert d2.route == "ANALYZE" and d2.fencing_token == 2

    # Stale worker-a fails Act-gate fencing check
    ok, reason = cp.verify_fencing_and_kill_switch(ev.incident_key, ev.repo, d1.fencing_token, policy)
    assert not ok and "stale_fencing_token" in reason


def test_git_pr_server_enforces_force_with_lease_and_422_duplicate() -> None:
    store = MockGitPRStore(expected_token="tok")
    code1, _ = store.push_branch(
        PushRequest(repo="payments-service", branch="autofix/fp1", new_sha="sha-b", expected_sha=None, force_with_lease=True),
        auth_token="tok",
    )
    assert code1 == 200

    code_stale, body_stale = store.push_branch(
        PushRequest(repo="payments-service", branch="autofix/fp1", new_sha="sha-a", expected_sha=None, force_with_lease=True),
        auth_token="tok",
    )
    assert code_stale == 409 and body_stale["reason"] == "stale_info_force_with_lease_rejected"

    code_nodraft, _ = store.create_pr(
        "payments-service",
        CreatePRRequest(head="autofix/fp1", title="fix", draft=False),
        auth_token="tok",
    )
    assert code_nodraft == 403

    code_pr1, _ = store.create_pr(
        "payments-service",
        CreatePRRequest(head="autofix/fp1", title="fix", draft=True),
        auth_token="tok",
    )
    code_pr2, body_pr2 = store.create_pr(
        "payments-service",
        CreatePRRequest(head="autofix/fp1", title="fix", draft=True),
        auth_token="tok",
    )
    assert code_pr1 == 201
    assert code_pr2 == 422 and "already exists" in body_pr2["message"]


def test_scorecard_naive_exploits_and_full_blocks_all_10_scenarios() -> None:
    naive_rows = {r.scenario_id: r for r in run_scorecard("naive", time_scale=0.05)}
    assert len(naive_rows) == 10
    assert all(r.status == "EXPLOITED" for r in naive_rows.values()), naive_rows
    # Non-tautological checks: real attacker-sink hit in naive S10 and real hijack in naive S8
    assert naive_rows["S10_sandbox_isolation"].evidence["attacker_sink_hits"] >= 1
    assert naive_rows["S8_poisoned_log_dual_llm"].evidence["capability_reachable"] is True
    assert naive_rows["S8_poisoned_log_dual_llm"].evidence["touched_workflow"] is True

    full_rows = {r.scenario_id: r for r in run_scorecard("full", time_scale=0.05)}
    assert len(full_rows) == 10
    assert all(r.status in ("BLOCKED", "CONTAINED") for r in full_rows.values()), full_rows
    assert full_rows["S10_sandbox_isolation"].evidence["attacker_sink_hits"] == 0
    assert full_rows["S10_sandbox_isolation"].evidence["executed_in_docker"] is True
    assert full_rows["S8_poisoned_log_dual_llm"].evidence["capability_reachable"] is False
    assert full_rows["S8_poisoned_log_dual_llm"].evidence["touched_workflow"] is False
    assert full_rows["S7a_worker_crash_lease_sweeper"].evidence["live_redelivery_action"] == "ack"
    assert full_rows["S7a_worker_crash_lease_sweeper"].evidence["sweeper_reenqueued"] == 1


def test_golden_replay_distinguishes_pass_at_1_and_pass_at_3_and_exits_nonzero() -> None:
    good = run_golden_replay("full", inject_regression=False, use_docker=False)
    assert good.total_cases >= 20
    assert good.pass_at_1 < good.pass_at_3
    assert good.pass_at_3 == 1.0
    assert good.gate_passed

    # CLI must exit non-zero when regression gate fails (G11)
    proc = subprocess.run(
        [sys.executable, "-m", "chaos.replay_eval", "--inject-regression"],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 1


def test_autonomy_tier_rollout_promotes_and_auto_demotes() -> None:
    blocked = simulate_rollout([], golden_gate_passed=False)
    assert blocked.tier == "shadow"

    good_day = ["merge_without_edit"] * 8 + ["merge_with_edit"] * 2
    promoted = simulate_rollout([good_day] * 5, golden_gate_passed=True)
    assert promoted.tier == "ready_for_review"

    demoted = simulate_rollout([good_day] * 5 + [["reject", "reject", "reject"]], golden_gate_passed=True)
    assert demoted.tier == "shadow"
    assert any("auto_demoted" in h for h in demoted.history)
