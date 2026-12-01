---
time: 5 min
lab_status: to build
---

# Steps 6 to 9: what comes next

Each of these steps adds one control and reruns the attack it is meant to stop. Their commands are added to this guide as each one is built and tested.

| Step | What it adds | Attack that flips |
| --- | --- | --- |
| 6 | Ingress and egress Envoy, plus CSP and image stripping in the browser | T6 |
| 7 | Model Armor and Sensitive Data Protection, failing closed | T2 (injection) |
| 8 | An ADK 2.x workflow with a quarantine LLM and human approval before writes | T7 |
| 9 | VPC Service Controls perimeter, 400-day audit sink, kill switch | T8 |

![Step 6 adds ingress and egress Envoy plus CSP and image stripping in the browser.](img/step-6.png)
