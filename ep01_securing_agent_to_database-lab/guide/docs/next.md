---
time: 5 min
lab_status: to build
---

# Steps 5 to 9: what comes next

Each of these steps adds one control and reruns the attack it is meant to stop. Their commands are added to this guide as each one is built and tested.

| Step | What it adds | Attack that flips |
| --- | --- | --- |
| 5 | Keycloak and token exchange: a short-lived token locked to one tool server | T5 |
| 6 | Ingress and egress Envoy, plus CSP and image stripping in the browser | T6 |
| 7 | Model Armor and Sensitive Data Protection, failing closed | T2 (injection) |
| 8 | An ADK 2.x workflow with a quarantine LLM and human approval before writes | T7 |
| 9 | VPC Service Controls perimeter, 400-day audit sink, kill switch | T8 |

![Step 5 adds Keycloak and RFC 8693 token exchange.](img/step-5.png)
