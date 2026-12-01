---
time: 3 min
---

# Glossary

| Episode 02 Prose (Q8) | `#appendix-adk` / Code Symbol | Role |
| :--- | :--- | :--- |
| `FailureEvent` | `FailureEvent` | Compact pointer-only wake-up message emitted by Intake Receiver. |
| `IncidentReport` | `IntakeContract` | Typed schema emitted by toolless `quarantined_llm`. |
| `ProposedPatch` | `ProposalContract` | Candidate patch emitted by `privileged_llm`. |
| `RetryFeedback` | `FeedbackContract` | Clean-room failure feedback sent back to `privileged_llm` (`attempts < 3`). |
| `VerifiedPatch` | `VerifiedContract` | Clean-room verified patch passed to `commit_external_write`. |
| `Draft PR` | `DraftPRResult` | Output of `commit_external_write` on an `autofix/*` branch. |
