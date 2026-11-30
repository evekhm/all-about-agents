---
time: 5 min
lab_status: to build
---

# Steps 3 to 9: what comes next

Each of these steps adds one control and reruns the attack it is meant to stop. Their commands are added to this guide as each one is built and tested.

| Step | What it adds | Attack that flips |
| --- | --- | --- |
| 3 | MCP Toolbox: the model no longer writes SQL or names the user | T1, T4 |
| 4 | Row security and stored-procedure writes inside Cloud SQL | T3, T2 (PII) |
| 5 | Keycloak and token exchange: a short-lived token locked to one tool server | T5 |
| 6 | Ingress and egress Envoy, plus CSP and image stripping in the browser | T6 |
| 7 | Model Armor and Sensitive Data Protection, failing closed | T2 (injection) |
| 8 | An ADK 2.x workflow with a quarantine LLM and human approval before writes | T7 |
| 9 | VPC Service Controls perimeter, 400-day audit sink, kill switch | T8 |

Step 4 already has a preview, checked locally: a tool that forgets the owner filter sees all 5 orders before row security and none after it.

![Step 4 adds row security and stored-procedure writes inside the database.](img/step-4.png)
