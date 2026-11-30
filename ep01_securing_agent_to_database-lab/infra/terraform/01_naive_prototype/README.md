# Step 1 · Vulnerable prototype (`01_naive_prototype`)

The "before" picture from Episode 01, Figure 1, in its own project outside the perimeter. It is built the common way on purpose so that all eight attacks succeed: open internet egress through Cloud NAT, Cloud SQL over VPC peering, and a single admin password handed to the agent.

Synthetic data only. The web services sit behind IAP, so only `lab_users` can reach them.

Apply step 0 first. The services (naive agent and attacker sink) are deployed with `gcloud` after this module; see [the lab guide](../../../guide/docs/step-1-deploy.md), step 1.
