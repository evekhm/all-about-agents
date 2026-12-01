---
time: 15 min
---

# Block 3 · Workflow (Q7–Q9)

## Step 8 · Dual-LLM Quarantine & Abstain Routing (Q7, Q8, Q10)

Enable `step8_dual_llm`:

```bash
make scorecard PROFILE=step8_dual_llm
```

`S8_poisoned_log_dual_llm` flips to `BLOCKED`. The toolless `quarantined_llm` (`include_contents="none"`, `output_schema=IntakeContract`) normalizes raw logs as data before `route_intake` hands a typed contract to `privileged_llm` (or escalates flaky/unknown logs via the abstain exit).

## Step 9 · Clean-Room Verifier, Policy Bounds & Act Gate (Q7, Q10)

Enable `step9_verifier`:

```bash
make scorecard PROFILE=step9_verifier
```

`S9_test_deleter_verifier` flips to `BLOCKED`. `verify_proposal` runs `violates_policy_bounds` (blocking `.github/workflows/**`, `CODEOWNERS`, and test deletions) and verifies every patch inside a fresh `Sandbox 2` confirming pre-patch failure of `failing_test` followed by a full suite pass (up to `3` total attempts). `commit_external_write` opens draft PRs only on `autofix/*` branches.
