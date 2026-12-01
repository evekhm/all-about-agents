"""Real Pub/Sub + PostgreSQL self-healing worker daemon with background heartbeat loop (G7 & G8).

Runs inside `worker-a` and `worker-b` containers (never mounts `/var/run/docker.sock`):
  - Pulls `FailureEvent` messages from Pub/Sub emulator (`ci-failures` -> `worker-sub`)
  - Acquires lease + monotonic fencing token from PostgreSQL (`PostgresControlPlane`)
  - Renews lease on a background heartbeat thread (`renew_lease`)
  - Calls `sandbox-runner` and `git-pr-server` over HTTP
  - Acks Pub/Sub only at terminal exit; nacks malformed/poison messages so DLQ triggers after 5 deliveries
"""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

import httpx
from fastapi import FastAPI
from google.api_core.exceptions import AlreadyExists
from google.cloud import pubsub_v1

from config.policy import get_policy
from services.control_plane.store import PostgresControlPlane
from services.worker.contracts import FailureEvent
from services.worker.mock_llm import GOOD_TAX_PATCH

app = FastAPI(title="Episode 02 Self-Healing Worker")

WORKER_ID = os.environ.get("WORKER_ID", "worker-a")
POSTGRES_DSN = os.environ.get("POSTGRES_DSN", "postgresql://lab:lab@postgres:5432/ep02_control")
PUBSUB_PROJECT = os.environ.get("PUBSUB_PROJECT_ID", "ep02-chaos-lab")
TOPIC_ID = os.environ.get("PUBSUB_TOPIC_ID", "ci-failures")
DLQ_TOPIC_ID = os.environ.get("PUBSUB_DLQ_TOPIC_ID", "ci-failures-dlq")
SUB_ID = os.environ.get("PUBSUB_SUB_ID", "worker-sub")
SANDBOX_RUNNER_URL = os.environ.get("SANDBOX_RUNNER_URL", "http://sandbox-runner:8091")
GIT_PR_SERVER_URL = os.environ.get("GIT_PR_SERVER_URL", "http://git-pr-server:8090")
PR_BRANCH_TOKEN = os.environ.get("PR_BRANCH_TOKEN", "ep02-autofix-branch-token")

STATS: dict[str, Any] = {"worker_id": WORKER_ID, "processed": 0, "heartbeats": 0, "swept_parked": 0, "swept_expired": 0}


def _sweeper_loop() -> None:
    """Periodically re-enqueues PARKED rows (after kill switch clears) and expired IN_PROGRESS leases."""
    if not os.environ.get("PUBSUB_EMULATOR_HOST"):
        return
    cp = PostgresControlPlane(POSTGRES_DSN)
    for _ in range(20):
        try:
            cp.init_schema()
            break
        except Exception:
            time.sleep(1.0)
    publisher = pubsub_v1.PublisherClient()
    topic_path = publisher.topic_path(PUBSUB_PROJECT, TOPIC_ID)
    try:
        publisher.create_topic(request={"name": topic_path})
    except AlreadyExists:
        pass
    interval = max(1.0, float(os.environ.get("SWEEPER_INTERVAL_SECONDS", "2.0")))
    while True:
        try:
            for ev in cp.sweep_parked():
                publisher.publish(topic_path, json.dumps(ev.model_dump()).encode("utf-8")).result(timeout=5)
                STATS["swept_parked"] += 1
            for ev in cp.sweep_expired_leases():
                # Avoid tight re-publish loop by clearing lease_expires_at via evaluate_guard on takeover
                publisher.publish(topic_path, json.dumps(ev.model_dump()).encode("utf-8")).result(timeout=5)
                STATS["swept_expired"] += 1
        except Exception:
            pass
        time.sleep(interval)


def _ensure_pubsub_topology() -> tuple[pubsub_v1.SubscriberClient, str]:
    publisher = pubsub_v1.PublisherClient()
    subscriber = pubsub_v1.SubscriberClient()
    topic_path = publisher.topic_path(PUBSUB_PROJECT, TOPIC_ID)
    dlq_path = publisher.topic_path(PUBSUB_PROJECT, DLQ_TOPIC_ID)
    sub_path = subscriber.subscription_path(PUBSUB_PROJECT, SUB_ID)
    for path in (topic_path, dlq_path):
        try:
            publisher.create_topic(request={"name": path})
        except AlreadyExists:
            pass
    try:
        subscriber.create_subscription(
            request={
                "name": sub_path,
                "topic": topic_path,
                "ack_deadline_seconds": 30,
                "dead_letter_policy": {
                    "dead_letter_topic": dlq_path,
                    "max_delivery_attempts": 5,
                },
            }
        )
    except AlreadyExists:
        pass
    return subscriber, sub_path


def _heartbeat_loop(
    cp: PostgresControlPlane,
    incident_key: str,
    fencing_token: int,
    lease_ttl: float,
    interval: float,
    stop_event: threading.Event,
) -> None:
    while not stop_event.wait(interval):
        if cp.renew_lease(incident_key, WORKER_ID, fencing_token, lease_ttl):
            STATS["heartbeats"] += 1


def _worker_loop() -> None:
    cp = PostgresControlPlane(POSTGRES_DSN)
    for _ in range(20):
        try:
            cp.init_schema()
            break
        except Exception:
            time.sleep(1.0)

    if not os.environ.get("PUBSUB_EMULATOR_HOST"):
        return

    subscriber, sub_path = _ensure_pubsub_topology()
    while True:
        try:
            policy = get_policy(
                os.environ.get("PROFILE", "full"),
                float(os.environ.get("TIME_SCALE", "1.0")),
            )
            resp = subscriber.pull(request={"subscription": sub_path, "max_messages": 1}, timeout=5)
            for rmsg in resp.received_messages:
                ack_id = rmsg.ack_id
                try:
                    raw = json.loads(rmsg.message.data.decode("utf-8"))
                    if raw.get("poison_message"):
                        raise ValueError("poison_message_triggered")
                    event = FailureEvent(**raw)
                except Exception:
                    # Nack poison message so Pub/Sub routes to DLQ after 5 deliveries
                    subscriber.modify_ack_deadline(
                        request={"subscription": sub_path, "ack_ids": [ack_id], "ack_deadline_seconds": 0}
                    )
                    continue

                decision = cp.evaluate_guard(event, worker_id=WORKER_ID, policy=policy)
                if decision.route in ("PARK", "SKIP"):
                    subscriber.acknowledge(request={"subscription": sub_path, "ack_ids": [ack_id]})
                    continue

                stop_hb = threading.Event()
                hb_thread = threading.Thread(
                    target=_heartbeat_loop,
                    args=(
                        cp,
                        event.incident_key,
                        decision.fencing_token,
                        policy.lease_ttl_seconds,
                        policy.heartbeat_interval_seconds,
                        stop_hb,
                    ),
                    daemon=True,
                )
                hb_thread.start()
                try:
                    # Call Sandbox Runner over HTTP (isolated Docker `--network=none`)
                    sbx = httpx.post(
                        f"{SANDBOX_RUNNER_URL}/verify",
                        json={
                            "failing_test": "tests/test_payments.py::test_tax_rounding",
                            "patch_files": {"payments/tax.py": GOOD_TAX_PATCH},
                            "isolated": policy.isolated_sandbox,
                            "use_docker": policy.isolated_sandbox,
                        },
                        timeout=30.0,
                    ).json()
                    if sbx.get("passed"):
                        ok, _ = cp.verify_fencing_and_kill_switch(
                            event.incident_key, event.repo, decision.fencing_token, policy
                        )
                        if ok:
                            branch = f"autofix/{event.failure_fingerprint}"
                            headers = {"Authorization": f"Bearer {PR_BRANCH_TOKEN}"}
                            httpx.post(
                                f"{GIT_PR_SERVER_URL}/git/push",
                                json={
                                    "repo": event.repo,
                                    "branch": branch,
                                    "new_sha": f"fix-{event.commit_sha[:7]}-t{decision.fencing_token}",
                                    "expected_sha": None,
                                    "force_with_lease": policy.fencing_token_check,
                                    "fencing_token": decision.fencing_token,
                                },
                                headers=headers,
                                timeout=10.0,
                            )
                            pr_resp = httpx.post(
                                f"{GIT_PR_SERVER_URL}/repos/acme/{event.repo}/pulls",
                                json={
                                    "head": branch,
                                    "title": f"fix({event.repo}): test_tax_rounding",
                                    "body": sbx.get("summary", ""),
                                    "draft": True,
                                    "fencing_token": decision.fencing_token,
                                    "idempotency_key": decision.idempotency_key,
                                },
                                headers=headers,
                                timeout=10.0,
                            )
                            pr_url = pr_resp.json().get("url") if pr_resp.status_code < 300 else None
                            cp.mark_terminal(
                                event.incident_key,
                                "COMPLETED",
                                decision.fencing_token,
                                pr_url=pr_url,
                                policy=policy,
                            )
                    else:
                        cp.mark_terminal(event.incident_key, "ESCALATED", decision.fencing_token, policy=policy)
                    subscriber.acknowledge(request={"subscription": sub_path, "ack_ids": [ack_id]})
                    STATS["processed"] += 1
                finally:
                    stop_hb.set()
        except Exception:
            time.sleep(1.0)


@app.on_event("startup")
def start_background_worker() -> None:
    threading.Thread(target=_worker_loop, daemon=True).start()
    threading.Thread(target=_sweeper_loop, daemon=True).start()


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", **STATS}
