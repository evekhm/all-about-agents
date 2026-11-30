# Runbook for a coding agent: build and test the Episode 01 lab

You are working in the user's own environment: their machine, their `gcloud` login, their Google Cloud folder. Your job is to build the lab step by step, run it for real, and close the open gaps. The user reviews the result.

## Read first

1. [guide/docs/](../guide/docs/): the lab guide, one Markdown page per step, with the commands and what "you should see". The same pages build the docs site (`guide/site/`) and the single page (`index.html`).
2. [PROGRESS.md](../PROGRESS.md): what is built and verified, plus the "Known gaps found in review" table.
3. [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md): the design decisions, especially items 11, 13, 16 and 17 in section 7.
4. The episode itself, `../../ep01_securing_agent_to_database.html`, for what each step is meant to prove.

Work on the branch `ep01-proofread` (or a branch from it).

## Rules

- **One step at a time, in order.** Finish a step's "done when" before starting the next. After each step, commit and push with a message that names the step.
- **Evidence, not assumptions.** Mark an item verified in PROGRESS.md only after running it and seeing the result. Write down what you ran and what came back: a command, a short output, a trace ID or a log query. Live model runs record what happened; deterministic assertions use the scripted model.
- **No real identifiers in git.** Project IDs, numbers, the org ID, the billing account, emails, URLs and tokens go in `.env` and `terraform.tfvars` (both git-ignored). Check `git diff --cached` before every commit.
- **Ask the user first** before:
  - organization-level changes (VPC Service Controls, org policies, workforce pools);
  - granting roles to people;
  - destroying anything;
  - anything that could push spend past the budget set in step 0.

  If you're blocked by a permission or an org policy, stop and report the exact error and what would unblock it.
- **Code style.** Python: type hints on every function argument, return type and declared variable. ADK: 2.x only (graph `Workflow`, `RequestInput` returned by a node), no ADK 1.x patterns. Run `.venv/bin/pytest -q tests` before every push; it must pass, including `tests/test_snippet_sync.py`.
- **The episode article is the user's.** If a live result contradicts what Episode 01 says, don't edit the article. Add the finding to a "Findings for Episode 01" section at the end of PROGRESS.md: the article's claim, what you observed, and the evidence.
- **Keep the guide true.** When a step works, add or update its page in `guide/docs/` with the exact commands that worked, in the same shape as steps 0–2: front matter (`time`, `diagram`, `lab_status`, `flips`), a short story of what the step proves, a picture (`img/step-N.png`), the commands, "You should see", and a `!!! warning "If something goes wrong"` box. Add new pages to the nav in `guide/zensical.toml`. If the architecture changes, update `docs/lab_diagram.py`. Then run `make guide` (re-renders images, the docs site and `index.html`) and `.venv/bin/pytest -q tests`; `tests/test_guide.py` fails if either output is stale.

## Steps

**Prerequisites.**
- Read `.env` (the user fills it in from `.env.example`).
- Run the checks in the guide page "Collect your IDs and check permissions" (`guide/docs/permissions.md`): the user's roles on the folder and the effective org policies.
- Report anything that blocks steps 0–2 before you create resources.

**Step 0.**
- Run `terraform init && terraform validate` in all three modules under `infra/terraform/` and fix any errors. Validation has not been run before.
- Apply `00_projects`.

**Step 1.**
- Apply `01_naive_prototype` and deploy both services as the guide describes.
- Run every attack in the step 1 table with the live model and record the results in PROGRESS.md, "Attack tests", column "Prototype".
- If server-side T6 gets 401 or 403 from the sink's IAP, find the audience that Cloud Run with IAP accepts for programmatic calls, set `SINK_IAP_AUDIENCE`, and note it in the guide. If `db-f1-micro` is rejected, use the smallest tier that works and say so.

**Step 2.**
- Apply `02_governed_foundation`.
- Build the missing database setup job, then run it. It is a Cloud Run job in `data-mcp`:
  - Direct VPC egress into the Shared VPC `services` subnet. This needs `compute.networkUser` on the subnet for the job's service agents.
  - Cloud SQL Auth Proxy with `--psc`.
  - The built-in `postgres` user's password set by Terraform and stored in Secret Manager.
  - Loads `db/postgres/01_schema_and_seed.sql` and `02_views_and_roles.sql` only.
  - Grants `toolbox_read_sa` and `toolbox_write_sa` to the IAM database users.
- Prove from inside the VPC (the same job, or a throwaway one) that:
  - `*.googleapis.com` and `*.run.app` resolve to `10.255.0.10`;
  - the instance DNS name resolves to `10.10.2.50`;
  - an internet request (for example to `https://example.com`) fails.

**Step 3.**
- Deploy MCP Toolbox (read and write services, internal ingress) in `data-mcp`, with a Cloud SQL Auth Proxy sidecar and a `postgres` source on localhost.
- Pin a Toolbox version. Rewrite `config/tools.*.yaml` in that version's format, using the `generic` auth service.
- Fix `services/agent/mcp_client.py`:
  - send the token in the `<auth service name>_token` header;
  - refuse (raise) when no exchange function is configured, instead of forwarding `Token_in`.
- Build the governed agent service in `agent-rt`. Rerun T1 and T4 against it.

**Step 4.**
- Load `03_rls_and_procs.sql` with the setup job. Show the "tool that forgets the filter" result before and after (5 rows, then 0). Rerun T3 and the PII part of T2.

**Step 5.**
- Deploy Keycloak on Cloud Run behind IAP with the users Alice and Bob.
- Run the client-delegation token exchange hands-on (plan item 11; it has never been run). Make sure `Token_obo` carries `act`.
- Enforce `act.sub` in front of MCP Toolbox: `envoy-mcp-ingress.yaml` plus `tokenx_service.validate_obo_claims`. Rerun T5 by replaying `Token_in`.

**Step 6.**
- Ingress and egress Envoy as sidecars of the agent service, plus CSP and image stripping in the chat page. Rerun both halves of T6.

**Step 7.**
- The `ext_proc` screening callout with Model Armor and Sensitive Data Protection, failing closed. Rerun the injection part of T2.

**Step 8.**
- Complete `services/agent/workflow.py`: approval node, writer node, and the approval endpoint the UI calls. Test approve, reject, and a replayed approval against the same idempotency key. Rerun T7.

**Step 9.**
- Ask the user before creating the VPC Service Controls perimeter; start in dry-run mode.
- Turn on Data Access audit logs for `cloudsql.googleapis.com` and route them to the 400-day sink. Run `db/bigquery/03_chain_of_custody.sql` against real logs.
- Write and test the kill switch script (apply and revert). Rerun T8.

## Attack tests

Create `tests/attacks/` with one test per threat and two modes:
- **Scripted model:** asserts the outcome.
- **Live model:** records the outcome.

`attacks/mock_hijacked_llm.py` returns the same tool call on every turn, so inside an agent loop it never finishes. Change it to make the hostile call on the first turn and return text once a tool response comes back.

## When you stop

Report:
- which steps are done, with evidence;
- what is blocked and why;
- any findings for Episode 01;
- the current monthly spend estimate.
