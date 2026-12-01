"""Stateless Intake Receiver (Block 1 · Q1 & Q3).

Naive mode:
  - Accepts unsigned webhooks (no HMAC verification)
  - Attempts to publish raw inline build logs (fails Pub/Sub's 10 MB limit)
  - Runs synchronously, risking sender 10 s webhook timeout retries

Hardened mode (Step 2):
  - Verifies GitHub-style `X-Hub-Signature-256` HMAC-SHA256
  - Stores raw log externally and publishes a small pointer-only `FailureEvent`
  - Replies HTTP 200 in <100 ms after durable enqueue
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import uuid
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request

from config.policy import ControlPolicy, get_policy
from services.worker.contracts import FailureEvent, compute_failure_fingerprint

PUBSUB_MAX_MESSAGE_BYTES = 10 * 1024 * 1024  # 10 MB Google Cloud Pub/Sub message limit

app = FastAPI(title="Episode 02 Intake Receiver")

# In-memory blob store for local lab logs (simulates GCS/CI artifact URL)
LOG_BLOBS: dict[str, str] = {}
PUBLISHED_QUEUE: list[dict[str, Any]] = []


def compute_hmac_signature(secret: str, body: bytes) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_hmac_signature(secret: str, body: bytes, header_value: str | None) -> bool:
    if not header_value or not header_value.startswith("sha256="):
        return False
    expected = compute_hmac_signature(secret, body)
    return hmac.compare_digest(expected, header_value)


def _current_policy() -> ControlPolicy:
    return get_policy(
        os.environ.get("PROFILE", "full"),
        float(os.environ.get("TIME_SCALE", "1.0")),
    )


def process_webhook_request(
    raw_body: bytes,
    signature_header: str | None,
    policy: ControlPolicy,
    webhook_secret: str,
    publish_fn=None,
) -> tuple[int, dict[str, Any]]:
    """Core intake handler, usable both via FastAPI and directly in unit/chaos tests."""
    t0 = time.monotonic()

    if policy.verify_webhook_hmac and not verify_hmac_signature(
        webhook_secret, raw_body, signature_header
    ):
        return 401, {"error": "invalid_webhook_signature"}

    payload = json.loads(raw_body.decode("utf-8"))
    repo = payload["repo"]
    commit_sha = payload["commit_sha"]
    error_type = payload.get("error_type", "AssertionError")
    failing_test = payload.get("failing_test", "tests/test_payments.py::test_unknown")
    summary = payload.get("summary", "test failure")
    raw_log = payload.get("raw_log", "")
    delivery_id = payload.get("delivery_id", str(uuid.uuid4()))
    fixture_id = payload.get("fixture_id", "")

    fingerprint = payload.get("failure_fingerprint") or compute_failure_fingerprint(
        error_type, failing_test, summary
    )

    if not policy.pointer_only_intake:
        # Naive path: inline the full raw log in the queue message
        message = {
            "repo": repo,
            "commit_sha": commit_sha,
            "failure_fingerprint": fingerprint,
            "raw_log": raw_log,
            "delivery_id": delivery_id,
            "fixture_id": fixture_id,
        }
        encoded = json.dumps(message).encode("utf-8")
        if len(encoded) > PUBSUB_MAX_MESSAGE_BYTES:
            return 413, {
                "error": "pubsub_message_too_large",
                "bytes": len(encoded),
                "limit_bytes": PUBSUB_MAX_MESSAGE_BYTES,
            }
        if publish_fn:
            publish_fn(message)
        else:
            PUBLISHED_QUEUE.append(message)
        return 200, {
            "status": "enqueued_inline",
            "bytes": len(encoded),
            "elapsed_ms": round((time.monotonic() - t0) * 1000, 2),
        }

    # Hardened path: store log out-of-band, emit compact pointer-only FailureEvent
    log_id = f"{repo}/{commit_sha}/{delivery_id}"
    LOG_BLOBS[log_id] = raw_log
    event = FailureEvent(
        repo=repo,
        commit_sha=commit_sha,
        failure_fingerprint=fingerprint,
        log_pointer=f"logs://{log_id}",
        delivery_id=delivery_id,
        fixture_id=fixture_id,
    )
    msg = event.model_dump()
    if publish_fn:
        publish_fn(msg)
    else:
        PUBLISHED_QUEUE.append(msg)
    return 200, {
        "status": "enqueued_pointer",
        "event": msg,
        "bytes": len(json.dumps(msg).encode("utf-8")),
        "elapsed_ms": round((time.monotonic() - t0) * 1000, 2),
    }


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/logs/{log_id:path}")
def get_log(log_id: str) -> dict[str, str]:
    if log_id not in LOG_BLOBS:
        raise HTTPException(status_code=404, detail="log_not_found")
    return {"log_id": log_id, "content": LOG_BLOBS[log_id]}


def _pubsub_publish(message: dict[str, Any]) -> None:
    """Publish to Pub/Sub emulator when PUBSUB_EMULATOR_HOST is configured; else append in-memory."""
    if not os.environ.get("PUBSUB_EMULATOR_HOST"):
        PUBLISHED_QUEUE.append(message)
        return
    from google.api_core.exceptions import AlreadyExists
    from google.cloud import pubsub_v1

    project_id = os.environ.get("PUBSUB_PROJECT_ID", "ep02-chaos-lab")
    topic_id = os.environ.get("PUBSUB_TOPIC_ID", "ci-failures")
    publisher = pubsub_v1.PublisherClient()
    topic_path = publisher.topic_path(project_id, topic_id)
    try:
        publisher.create_topic(request={"name": topic_path})
    except AlreadyExists:
        pass
    publisher.publish(topic_path, json.dumps(message).encode("utf-8")).result(timeout=5)
    PUBLISHED_QUEUE.append(message)


@app.post("/webhook/ci")
async def receive_webhook(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None),
) -> dict[str, Any]:
    raw_body = await request.body()
    secret = os.environ.get("WEBHOOK_SECRET", "ep02-local-webhook-secret")
    code, body = process_webhook_request(
        raw_body=raw_body,
        signature_header=x_hub_signature_256,
        policy=_current_policy(),
        webhook_secret=secret,
        publish_fn=_pubsub_publish,
    )
    if code >= 400:
        raise HTTPException(status_code=code, detail=body)
    return body
