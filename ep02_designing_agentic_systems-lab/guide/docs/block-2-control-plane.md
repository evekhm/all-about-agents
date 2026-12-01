---
time: 20 min
---

# Block 2 · Control Plane (Q4–Q6)

## Step 4 · Dedupe Lock on `(repo, failure_fingerprint)` (Q4)

Enable `step4_dedupe`:

```bash
make scorecard PROFILE=step4_dedupe
```

`S4_dedupe_lock` flips to `BLOCKED`. Because `commit_sha` stays in `FailureEvent` and outside the dedupe key, three successive commits with the same bug produce exactly `1` draft PR and mark the duplicates `SKIPPED`.

## Step 5 · Multi-Repo Storm Breaker (Q4)

Enable `step5_storm`:

```bash
make scorecard PROFILE=step5_storm
```

`S5_storm_breaker` flips to `CONTAINED`. When `5` distinct repositories fail inside the 5-minute window, `guard_node` parks incoming failures and pauses workers instead of opening bogus PRs during a shared outage.

## Step 6 · Kill Switch & `PARKED` Sweeper (Q5)

Enable `step6_killswitch`:

```bash
make scorecard PROFILE=step6_killswitch
```

`S6_kill_switch_and_sweeper` flips to `CONTAINED`. The kill switch is read at run start and right before `commit_external_write` (taking effect within one step). Queued incidents are marked `PARKED` and acknowledged; once the flag clears, `sweep_parked()` re-enqueues them cleanly.

## Step 7 · Crash Recovery (`C4a`) & Stall Fencing (`C4b`) (Q6)

Enable `step7_fencing`:

```bash
make scorecard PROFILE=step7_fencing
```

Both halves of Q6 flip cleanly (aligned with the Episode 02 December 1, 2026 Update Note):

- **`S7a_worker_crash_lease_sweeper` (`C4a`):** A redelivery while a lease is live is acknowledged and dropped (`SKIP`, row unchanged). Once the `120 s` lease expires without a `30 s` heartbeat, `sweep_expired_leases()` re-enqueues the expired `IN_PROGRESS` row and Worker B acquires a higher monotonic `fencing_token`.
- **`S7b_worker_stall_fencing` (`C4b`):** When a stalled Worker A wakes up after Worker B took over, both the Act-gate transactional fencing check and `git push --force-with-lease=autofix/<fingerprint>:<expected_sha>` reject the stale write.
