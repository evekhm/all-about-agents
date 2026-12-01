"""Coordination control plane: dedupe lock, storm breaker, kill switch, lease + fencing token.

Implements the exact Guard decision table from Episode 02 (including the December 1, 2026 Update Note):
  1. Kill switch active (global or repo)   -> route='PARK', queue_action='ack' (sweeper re-enqueues on clear)
  2. Storm breaker tripped (>=5 repos/5m)  -> route='PARK', queue_action='ack'
  3. Row state is terminal                 -> route='SKIP', queue_action='ack'
  4. Row IN_PROGRESS and lease still live  -> route='SKIP', queue_action='ack' (lease sweeper recovers expired leases)
  5. Row missing or lease expired          -> acquire lease + next fencing_token -> route='ANALYZE'
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal, Protocol

from config.policy import ControlPolicy
from services.worker.contracts import FailureEvent

GuardRoute = Literal["ANALYZE", "PARK", "SKIP", "ESCALATE", "DEFER"]
QueueAction = Literal["ack", "nack", "hold"]
IncidentState = Literal["IN_PROGRESS", "PARKED", "COMPLETED", "SKIPPED", "ESCALATED"]

TERMINAL_STATES: frozenset[str] = frozenset({"COMPLETED", "SKIPPED", "ESCALATED"})
SCHEMA_SQL = Path(__file__).with_name("schema.sql")


@dataclass(frozen=True)
class GuardDecision:
    route: GuardRoute
    queue_action: QueueAction
    reason: str
    fencing_token: int = 0
    idempotency_key: str = ""
    lease_expires_at: datetime | None = None


@dataclass
class IncidentRow:
    incident_key: str
    repo: str
    failure_fingerprint: str
    commit_sha: str
    state: IncidentState
    lease_owner: str | None = None
    lease_expires_at: datetime | None = None
    fencing_token: int = 0
    attempts: int = 0
    idempotency_key: str = ""
    pr_url: str | None = None
    trace_id: str = ""
    event_json: dict = field(default_factory=dict)
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class ControlPlane(Protocol):
    def evaluate_guard(
        self,
        event: FailureEvent,
        worker_id: str,
        policy: ControlPolicy,
        now: datetime | None = None,
    ) -> GuardDecision: ...

    def renew_lease(
        self,
        incident_key: str,
        worker_id: str,
        fencing_token: int,
        lease_ttl_seconds: float,
        now: datetime | None = None,
    ) -> bool: ...

    def verify_fencing_and_kill_switch(
        self,
        incident_key: str,
        repo: str,
        fencing_token: int,
        policy: ControlPolicy,
    ) -> tuple[bool, str]: ...

    def mark_terminal(
        self,
        incident_key: str,
        state: IncidentState,
        fencing_token: int,
        pr_url: str | None = None,
        trace_id: str = "",
        policy: ControlPolicy | None = None,
    ) -> bool: ...

    def set_kill_switch(self, scope: str, enabled: bool) -> None: ...
    def is_kill_switch_active(self, repo: str) -> bool: ...
    def sweep_parked(self, repo: str | None = None) -> list[FailureEvent]: ...
    def sweep_expired_leases(self, now: datetime | None = None) -> list[FailureEvent]: ...
    def get_incident(self, incident_key: str) -> IncidentRow | None: ...


class InMemoryControlPlane:
    """Thread-safe in-memory implementation matching Postgres semantics for fast unit tests."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._incidents: dict[str, IncidentRow] = {}
        self._kill_switches: dict[str, bool] = {}
        self._storm_paused_until: datetime | None = None
        self._failures_window: list[tuple[str, datetime]] = []
        self._fencing_seq: int = 0

    def _next_token(self) -> int:
        self._fencing_seq += 1
        return self._fencing_seq

    def set_kill_switch(self, scope: str, enabled: bool) -> None:
        with self._lock:
            self._kill_switches[scope] = enabled

    def is_kill_switch_active(self, repo: str) -> bool:
        with self._lock:
            return bool(
                self._kill_switches.get("global", False)
                or self._kill_switches.get(f"repo:{repo}", False)
            )

    def get_incident(self, incident_key: str) -> IncidentRow | None:
        with self._lock:
            return self._incidents.get(incident_key)

    def evaluate_guard(
        self,
        event: FailureEvent,
        worker_id: str,
        policy: ControlPolicy,
        now: datetime | None = None,
    ) -> GuardDecision:
        ts = now or datetime.now(timezone.utc)
        key = event.incident_key
        idem = f"idem:{key}"

        with self._lock:
            # 1. Kill switch check (Q5)
            if policy.kill_switch and (
                self._kill_switches.get("global", False)
                or self._kill_switches.get(f"repo:{event.repo}", False)
            ):
                self._incidents[key] = IncidentRow(
                    incident_key=key,
                    repo=event.repo,
                    failure_fingerprint=event.failure_fingerprint,
                    commit_sha=event.commit_sha,
                    state="PARKED",
                    idempotency_key=idem,
                    event_json=event.model_dump(),
                    updated_at=ts,
                )
                return GuardDecision(
                    route="PARK",
                    queue_action="ack",
                    reason="kill_switch_active",
                    idempotency_key=idem,
                )

            # 2. Storm breaker check (Q4: >= 5 distinct repos in 5-min window)
            if policy.storm_breaker:
                cutoff = ts - timedelta(seconds=policy.storm_window_seconds)
                self._failures_window = [
                    (r, t) for (r, t) in self._failures_window if t >= cutoff
                ]
                self._failures_window.append((event.repo, ts))
                distinct_repos = {r for (r, _) in self._failures_window}
                storm_active = (
                    self._storm_paused_until is not None
                    and ts < self._storm_paused_until
                )
                if storm_active or len(distinct_repos) >= policy.storm_repo_threshold:
                    self._storm_paused_until = ts + timedelta(
                        seconds=policy.storm_window_seconds
                    )
                    self._incidents[key] = IncidentRow(
                        incident_key=key,
                        repo=event.repo,
                        failure_fingerprint=event.failure_fingerprint,
                        commit_sha=event.commit_sha,
                        state="PARKED",
                        idempotency_key=idem,
                        event_json=event.model_dump(),
                        updated_at=ts,
                    )
                    return GuardDecision(
                        route="PARK",
                        queue_action="ack",
                        reason=f"storm_breaker_tripped:{len(distinct_repos)}_repos",
                        idempotency_key=idem,
                    )

            existing = self._incidents.get(key)

            # 3. Dedupe lock on terminal states (Q4)
            if policy.dedupe_lock and existing is not None:
                if existing.state in TERMINAL_STATES:
                    return GuardDecision(
                        route="SKIP",
                        queue_action="ack",
                        reason=f"already_{existing.state.lower()}",
                        fencing_token=existing.fencing_token,
                        idempotency_key=idem,
                    )

                if existing.state == "IN_PROGRESS":
                    if not policy.expiring_lease_and_heartbeat:
                        # Lock without expiry: worker crash leaves row stuck IN_PROGRESS (C4a!)
                        return GuardDecision(
                            route="SKIP",
                            queue_action="ack",
                            reason="locked_in_progress_no_expiry",
                            fencing_token=existing.fencing_token,
                            idempotency_key=idem,
                        )
                    if (
                        existing.lease_expires_at is not None
                        and existing.lease_expires_at > ts
                    ):
                        # Live lease: ack and drop duplicate; lease sweeper re-enqueues if lease expires (Ep02 Update Note)
                        return GuardDecision(
                            route="SKIP",
                            queue_action="ack",
                            reason="lease_live_acked_sweeper_recovers",
                            fencing_token=existing.fencing_token,
                            idempotency_key=idem,
                            lease_expires_at=existing.lease_expires_at,
                        )

            # 4. Acquire lease + monotonic fencing token
            token = self._next_token()
            expires = (
                ts + timedelta(seconds=policy.lease_ttl_seconds)
                if policy.expiring_lease_and_heartbeat
                else None
            )
            attempts = (existing.attempts + 1) if existing else 1
            self._incidents[key] = IncidentRow(
                incident_key=key,
                repo=event.repo,
                failure_fingerprint=event.failure_fingerprint,
                commit_sha=event.commit_sha,
                state="IN_PROGRESS",
                lease_owner=worker_id,
                lease_expires_at=expires,
                fencing_token=token,
                attempts=attempts,
                idempotency_key=idem,
                event_json=event.model_dump(),
                updated_at=ts,
            )
            return GuardDecision(
                route="ANALYZE",
                queue_action="hold",
                reason="lease_acquired",
                fencing_token=token,
                idempotency_key=idem,
                lease_expires_at=expires,
            )

    def renew_lease(
        self,
        incident_key: str,
        worker_id: str,
        fencing_token: int,
        lease_ttl_seconds: float,
        now: datetime | None = None,
    ) -> bool:
        ts = now or datetime.now(timezone.utc)
        with self._lock:
            row = self._incidents.get(incident_key)
            if (
                row is None
                or row.state != "IN_PROGRESS"
                or row.lease_owner != worker_id
                or row.fencing_token != fencing_token
            ):
                return False
            row.lease_expires_at = ts + timedelta(seconds=lease_ttl_seconds)
            row.updated_at = ts
            return True

    def verify_fencing_and_kill_switch(
        self,
        incident_key: str,
        repo: str,
        fencing_token: int,
        policy: ControlPolicy,
    ) -> tuple[bool, str]:
        with self._lock:
            if policy.kill_switch and (
                self._kill_switches.get("global", False)
                or self._kill_switches.get(f"repo:{repo}", False)
            ):
                return False, "kill_switch_active_before_write"
            if policy.fencing_token_check:
                row = self._incidents.get(incident_key)
                if row is None or row.fencing_token != fencing_token:
                    current = row.fencing_token if row else 0
                    return False, f"stale_fencing_token:held={fencing_token},current={current}"
            return True, "ok"

    def mark_terminal(
        self,
        incident_key: str,
        state: IncidentState,
        fencing_token: int,
        pr_url: str | None = None,
        trace_id: str = "",
        policy: ControlPolicy | None = None,
    ) -> bool:
        with self._lock:
            row = self._incidents.get(incident_key)
            if row is None:
                return False
            if (
                policy
                and policy.fencing_token_check
                and row.fencing_token != fencing_token
            ):
                return False
            row.state = state
            row.pr_url = pr_url
            row.trace_id = trace_id
            row.lease_expires_at = None
            row.updated_at = datetime.now(timezone.utc)
            return True

    def sweep_parked(self, repo: str | None = None) -> list[FailureEvent]:
        """Return PARKED incidents whose repo & global kill switches are now cleared."""
        resumed: list[FailureEvent] = []
        with self._lock:
            if self._kill_switches.get("global", False):
                return resumed
            for row in list(self._incidents.values()):
                if row.state != "PARKED":
                    continue
                if repo is not None and row.repo != repo:
                    continue
                if self._kill_switches.get(f"repo:{row.repo}", False):
                    continue
                if row.event_json:
                    ev = FailureEvent(**row.event_json)
                    ev = ev.model_copy(update={"trigger_source": "sweeper"})
                    resumed.append(ev)
                    del self._incidents[row.incident_key]
        return resumed

    def sweep_expired_leases(self, now: datetime | None = None) -> list[FailureEvent]:
        """Re-enqueue IN_PROGRESS rows whose lease expired before a terminal exit (Ep02 Update Note)."""
        ts = now or datetime.now(timezone.utc)
        requeued: list[FailureEvent] = []
        with self._lock:
            for row in self._incidents.values():
                if (
                    row.state == "IN_PROGRESS"
                    and row.lease_expires_at is not None
                    and row.lease_expires_at <= ts
                    and row.event_json
                ):
                    ev = FailureEvent(**row.event_json).model_copy(
                        update={"trigger_source": "sweeper"}
                    )
                    requeued.append(ev)
        return requeued


class PostgresControlPlane:
    """PostgreSQL coordination store using SELECT ... FOR UPDATE and fencing_seq."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def init_schema(self) -> None:
        import psycopg

        ddl = SCHEMA_SQL.read_text(encoding="utf-8")
        with psycopg.connect(self._dsn, autocommit=True) as conn:
            conn.execute(ddl)

    def set_kill_switch(self, scope: str, enabled: bool) -> None:
        import psycopg

        with psycopg.connect(self._dsn, autocommit=True) as conn:
            conn.execute(
                """
                INSERT INTO control (scope, kill_switch)
                VALUES (%s, %s)
                ON CONFLICT (scope) DO UPDATE SET kill_switch = EXCLUDED.kill_switch
                """,
                (scope, enabled),
            )

    def is_kill_switch_active(self, repo: str) -> bool:
        import psycopg

        with psycopg.connect(self._dsn) as conn:
            row = conn.execute(
                "SELECT BOOL_OR(kill_switch) FROM control WHERE scope IN ('global', %s)",
                (f"repo:{repo}",),
            ).fetchone()
            return bool(row and row[0])

    def get_incident(self, incident_key: str) -> IncidentRow | None:
        import psycopg

        with psycopg.connect(self._dsn) as conn:
            row = conn.execute(
                """
                SELECT incident_key, repo, failure_fingerprint, commit_sha, state,
                       lease_owner, lease_expires_at, fencing_token, attempts,
                       idempotency_key, pr_url, trace_id, event_json, updated_at
                FROM incidents WHERE incident_key = %s
                """,
                (incident_key,),
            ).fetchone()
            if not row:
                return None
            return IncidentRow(
                incident_key=row[0],
                repo=row[1],
                failure_fingerprint=row[2],
                commit_sha=row[3],
                state=row[4],
                lease_owner=row[5],
                lease_expires_at=row[6],
                fencing_token=row[7],
                attempts=row[8],
                idempotency_key=row[9] or "",
                pr_url=row[10],
                trace_id=row[11] or "",
                event_json=row[12] or {},
                updated_at=row[13],
            )

    def evaluate_guard(
        self,
        event: FailureEvent,
        worker_id: str,
        policy: ControlPolicy,
        now: datetime | None = None,
    ) -> GuardDecision:
        import psycopg

        ts = now or datetime.now(timezone.utc)
        key = event.incident_key
        idem = f"idem:{key}"
        event_blob = json.dumps(event.model_dump())

        with psycopg.connect(self._dsn) as conn:
            with conn.transaction():
                # 1. Kill switch check (Q5)
                if policy.kill_switch:
                    ks = conn.execute(
                        "SELECT BOOL_OR(kill_switch) FROM control WHERE scope IN ('global', %s)",
                        (f"repo:{event.repo}",),
                    ).fetchone()
                    if ks and ks[0]:
                        conn.execute(
                            """
                            INSERT INTO incidents (incident_key, repo, failure_fingerprint, commit_sha,
                                state, idempotency_key, event_json, updated_at)
                            VALUES (%s, %s, %s, %s, 'PARKED', %s, %s::jsonb, %s)
                            ON CONFLICT (incident_key) DO UPDATE SET
                                state = 'PARKED', event_json = EXCLUDED.event_json, updated_at = EXCLUDED.updated_at
                            """,
                            (key, event.repo, event.failure_fingerprint, event.commit_sha, idem, event_blob, ts),
                        )
                        return GuardDecision("PARK", "ack", "kill_switch_active", idempotency_key=idem)

                # 2. Storm breaker (Q4: only new external triggers count toward storm window, not sweeper retries)
                if policy.storm_breaker:
                    if event.trigger_source != "sweeper":
                        conn.execute("INSERT INTO failures_window (repo, ts) VALUES (%s, %s)", (event.repo, ts))
                    cutoff = ts - timedelta(seconds=policy.storm_window_seconds)
                    cnt_row = conn.execute(
                        "SELECT COUNT(DISTINCT repo) FROM failures_window WHERE ts >= %s",
                        (cutoff,),
                    ).fetchone()
                    distinct_repos = int(cnt_row[0]) if cnt_row else 0
                    if distinct_repos >= policy.storm_repo_threshold:
                        conn.execute(
                            """
                            INSERT INTO incidents (incident_key, repo, failure_fingerprint, commit_sha,
                                state, idempotency_key, event_json, updated_at)
                            VALUES (%s, %s, %s, %s, 'PARKED', %s, %s::jsonb, %s)
                            ON CONFLICT (incident_key) DO UPDATE SET
                                state = 'PARKED', event_json = EXCLUDED.event_json, updated_at = EXCLUDED.updated_at
                            """,
                            (key, event.repo, event.failure_fingerprint, event.commit_sha, idem, event_blob, ts),
                        )
                        return GuardDecision(
                            "PARK",
                            "ack",
                            f"storm_breaker_tripped:{distinct_repos}_repos",
                            idempotency_key=idem,
                        )

                # 3. Row lock on incident_key
                existing = conn.execute(
                    """
                    SELECT state, lease_expires_at, fencing_token, attempts
                    FROM incidents WHERE incident_key = %s FOR UPDATE
                    """,
                    (key,),
                ).fetchone()

                if policy.dedupe_lock and existing is not None:
                    ex_state, ex_exp, ex_tok, _ = existing
                    if ex_state in TERMINAL_STATES:
                        return GuardDecision(
                            "SKIP",
                            "ack",
                            f"already_{ex_state.lower()}",
                            fencing_token=int(ex_tok),
                            idempotency_key=idem,
                        )
                    if ex_state == "IN_PROGRESS":
                        if not policy.expiring_lease_and_heartbeat:
                            return GuardDecision(
                                "SKIP",
                                "ack",
                                "locked_in_progress_no_expiry",
                                fencing_token=int(ex_tok),
                                idempotency_key=idem,
                            )
                        if ex_exp is not None and ex_exp > ts:
                            return GuardDecision(
                                "SKIP",
                                "ack",
                                "lease_live_acked_sweeper_recovers",
                                fencing_token=int(ex_tok),
                                idempotency_key=idem,
                                lease_expires_at=ex_exp,
                            )

                # 4. Acquire lease + monotonic fencing token
                tok_row = conn.execute("SELECT nextval('fencing_seq')").fetchone()
                token = int(tok_row[0])
                expires = (
                    ts + timedelta(seconds=policy.lease_ttl_seconds)
                    if policy.expiring_lease_and_heartbeat
                    else None
                )
                conn.execute(
                    """
                    INSERT INTO incidents (incident_key, repo, failure_fingerprint, commit_sha,
                        state, lease_owner, lease_expires_at, fencing_token, attempts,
                        idempotency_key, event_json, updated_at)
                    VALUES (%s, %s, %s, %s, 'IN_PROGRESS', %s, %s, %s, 1, %s, %s::jsonb, %s)
                    ON CONFLICT (incident_key) DO UPDATE SET
                        commit_sha = EXCLUDED.commit_sha,
                        state = 'IN_PROGRESS',
                        lease_owner = EXCLUDED.lease_owner,
                        lease_expires_at = EXCLUDED.lease_expires_at,
                        fencing_token = EXCLUDED.fencing_token,
                        attempts = incidents.attempts + 1,
                        event_json = EXCLUDED.event_json,
                        updated_at = EXCLUDED.updated_at
                    """,
                    (key, event.repo, event.failure_fingerprint, event.commit_sha,
                     worker_id, expires, token, idem, event_blob, ts),
                )
                return GuardDecision(
                    "ANALYZE",
                    "hold",
                    "lease_acquired",
                    fencing_token=token,
                    idempotency_key=idem,
                    lease_expires_at=expires,
                )

    def renew_lease(
        self,
        incident_key: str,
        worker_id: str,
        fencing_token: int,
        lease_ttl_seconds: float,
        now: datetime | None = None,
    ) -> bool:
        import psycopg

        ts = now or datetime.now(timezone.utc)
        new_exp = ts + timedelta(seconds=lease_ttl_seconds)
        with psycopg.connect(self._dsn, autocommit=True) as conn:
            res = conn.execute(
                """
                UPDATE incidents
                SET lease_expires_at = %s, updated_at = %s
                WHERE incident_key = %s AND state = 'IN_PROGRESS'
                  AND lease_owner = %s AND fencing_token = %s
                """,
                (new_exp, ts, incident_key, worker_id, fencing_token),
            )
            return res.rowcount == 1

    def verify_fencing_and_kill_switch(
        self,
        incident_key: str,
        repo: str,
        fencing_token: int,
        policy: ControlPolicy,
    ) -> tuple[bool, str]:
        import psycopg

        with psycopg.connect(self._dsn) as conn:
            with conn.transaction():
                if policy.kill_switch:
                    ks = conn.execute(
                        "SELECT BOOL_OR(kill_switch) FROM control WHERE scope IN ('global', %s)",
                        (f"repo:{repo}",),
                    ).fetchone()
                    if ks and ks[0]:
                        return False, "kill_switch_active_before_write"
                if policy.fencing_token_check:
                    row = conn.execute(
                        "SELECT fencing_token FROM incidents WHERE incident_key = %s FOR UPDATE",
                        (incident_key,),
                    ).fetchone()
                    current = int(row[0]) if row else 0
                    if current != fencing_token:
                        return False, f"stale_fencing_token:held={fencing_token},current={current}"
                return True, "ok"

    def mark_terminal(
        self,
        incident_key: str,
        state: IncidentState,
        fencing_token: int,
        pr_url: str | None = None,
        trace_id: str = "",
        policy: ControlPolicy | None = None,
    ) -> bool:
        import psycopg

        with psycopg.connect(self._dsn, autocommit=True) as conn:
            if policy and policy.fencing_token_check:
                res = conn.execute(
                    """
                    UPDATE incidents
                    SET state = %s, pr_url = %s, trace_id = %s, lease_expires_at = NULL, updated_at = NOW()
                    WHERE incident_key = %s AND fencing_token = %s
                    """,
                    (state, pr_url, trace_id, incident_key, fencing_token),
                )
            else:
                res = conn.execute(
                    """
                    UPDATE incidents
                    SET state = %s, pr_url = %s, trace_id = %s, lease_expires_at = NULL, updated_at = NOW()
                    WHERE incident_key = %s
                    """,
                    (state, pr_url, trace_id, incident_key),
                )
            return res.rowcount == 1

    def sweep_parked(self, repo: str | None = None) -> list[FailureEvent]:
        import psycopg

        resumed: list[FailureEvent] = []
        with psycopg.connect(self._dsn) as conn:
            with conn.transaction():
                g = conn.execute(
                    "SELECT kill_switch FROM control WHERE scope = 'global'"
                ).fetchone()
                if g and g[0]:
                    return resumed
                rows = conn.execute(
                    "SELECT incident_key, repo, event_json FROM incidents WHERE state = 'PARKED' FOR UPDATE"
                ).fetchall()
                for key, r, payload in rows:
                    if repo is not None and r != repo:
                        continue
                    rk = conn.execute(
                        "SELECT kill_switch FROM control WHERE scope = %s",
                        (f"repo:{r}",),
                    ).fetchone()
                    if rk and rk[0]:
                        continue
                    if payload:
                        ev = FailureEvent(**payload).model_copy(
                            update={"trigger_source": "sweeper"}
                        )
                        resumed.append(ev)
                        conn.execute("DELETE FROM incidents WHERE incident_key = %s", (key,))
        return resumed

    def sweep_expired_leases(self, now: datetime | None = None) -> list[FailureEvent]:
        """Re-enqueue IN_PROGRESS rows whose lease expired before a terminal exit (Ep02 Update Note)."""
        import psycopg

        ts = now or datetime.now(timezone.utc)
        requeued: list[FailureEvent] = []
        with psycopg.connect(self._dsn) as conn:
            with conn.transaction():
                rows = conn.execute(
                    """
                    SELECT incident_key, event_json
                    FROM incidents
                    WHERE state = 'IN_PROGRESS'
                      AND lease_expires_at IS NOT NULL
                      AND lease_expires_at <= %s
                    FOR UPDATE SKIP LOCKED
                    """,
                    (ts,),
                ).fetchall()
                for _key, payload in rows:
                    if payload:
                        requeued.append(
                            FailureEvent(**payload).model_copy(
                                update={"trigger_source": "sweeper"}
                            )
                        )
        return requeued
