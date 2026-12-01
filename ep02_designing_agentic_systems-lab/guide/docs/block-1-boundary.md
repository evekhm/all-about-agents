---
time: 15 min
---

# Block 1 · Boundary (Q1–Q3)

## Step 2 · Pointer-Only Intake, HMAC Verification & Durable Queue (Q1, Q3)

Enable `step2_boundary` (`verify_webhook_hmac`, `pointer_only_intake`, `async_durable_queue`, `ack_at_terminal_exit`):

```bash
make scorecard PROFILE=step2_boundary
```

`S2_boundary_hmac_pointer` flips from `EXPLOITED` to `BLOCKED`:

- Unsigned webhooks return `HTTP 401`.
- An 11 MB build log is stored out-of-band and published as a compact pointer-only `FailureEvent` (`~250` bytes), returning `HTTP 200` in under `100 ms`.
- Messages are acknowledged only at terminal states (`COMPLETED`, `SKIPPED`, `ESCALATED`, `PARKED`), with a Dead-Letter Queue after `5` failed deliveries.

## Step 3 · Step and Token Budget Caps (Q2)

Enable `step3_budget` (`enforce_step_and_token_budget`, `max_tool_steps=8`, `max_tokens_per_case=25_000`, `timeout=90.0`):

```bash
make scorecard PROFILE=step3_budget
```

`S3_step_token_budget` flips from `EXPLOITED` to `CONTAINED`: `enforce_step_budget` aborts the runaway loop at the cap and transitions the case to `ESCALATED`.
