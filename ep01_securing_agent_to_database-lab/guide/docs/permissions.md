---
time: 15 min
lab_status: ready
---

# Collect your IDs and check permissions

Every value goes into one file, `.env`, which git ignores. Every later step reads from it.

```bash
cp .env.example .env
```

## Values to collect

| Name | What it is | How to get it |
| --- | --- | --- |
| `ORG_ID` | your organization | `gcloud organizations list` |
| `BILLING_ACCOUNT` | who pays | `gcloud billing accounts list` (must be open) |
| `FOLDER_ID` | where the five projects go | create it, below |
| `LAB_USER` | you; IAP lets you open the lab's pages | `gcloud config get-value account` |
| `QUOTA_PROJECT` | an existing project of yours, billed for Terraform's own API calls | for example a spike project |
| `REGION` | where things run | `us-central1` |
| `MONTHLY_BUDGET_USD` | optional budget alert | a number, or `0` |
| `MODEL` | Gemini model ID for live runs | `gemini-3.8-flash` (default) |
| `IAP_PROGRAMMATIC_AUDIENCE` | optional org-internal OAuth client ID for CLI/job calls through IAP | created in Step 1 |

## Create the folder

Load what you've filled in so far, then create the folder. If you can't create folders, ask an admin to create it and give you the roles below.

```bash
set -a && source .env && set +a
gcloud resource-manager folders create --display-name="ep01-agentic-governance" --organization="$ORG_ID"
gcloud resource-manager folders list --organization="$ORG_ID"
```

Copy the folder's number into `FOLDER_ID` in `.env`.

## Point Terraform's API calls at your quota project

Some APIs used here (budgets, workforce pools, VPC Service Controls) need a project to bill their calls to:

```bash
set -a && source .env && set +a
gcloud auth application-default set-quota-project "$QUOTA_PROJECT"
```

## Roles you need

You become Owner of each project you create, so roles are only needed above the projects.

| Role | Where | Needed from |
| --- | --- | --- |
| Project Creator | the folder | step 0 |
| Billing Account User | the billing account | step 0 |
| Billing Account Costs Manager | the billing account | step 0, only with a budget |
| Compute Shared VPC Admin | the folder or organization | step 2 |
| Workforce Identity Pool Admin | the organization | step 5 |
| Access Context Manager Admin | the organization | step 9 |
| Organization Policy Administrator | the folder or organization | step 9 |

Check what you hold on the folder:

```bash
gcloud resource-manager folders get-iam-policy "$FOLDER_ID" \
  --flatten="bindings[].members" --filter="bindings.members:user:$LAB_USER" \
  --format="value(bindings.role)"
```

## Organization policies that could block the lab

```bash
set -a && source .env && set +a
gcloud services enable orgpolicy.googleapis.com --project="$QUOTA_PROJECT"
for c in run.managed.requireInvokerIam run.allowedIngress compute.restrictVpcPeering \
         gcp.resourceLocations iam.allowedPolicyMemberDomains vertexai.allowedModels \
         iam.managed.disableAccessPolicyBinding; do
  echo "== $c"
  gcloud org-policies describe "constraints/$c" --folder="$FOLDER_ID" --effective \
    --billing-project="$QUOTA_PROJECT" 2>&1 | head -20
done
```

| Policy | The lab needs |
| --- | --- |
| `run.managed.requireInvokerIam` | expected to be enforced; the lab's web pages run behind IAP |
| `run.allowedIngress` | ingress `all` allowed; Cloud Run with IAP uses it |
| `compute.restrictVpcPeering` | peering allowed in the prototype project (step 1 uses it on purpose) |
| `gcp.resourceLocations` | `us-central1`, the `US` multi-region and `global` |
| `iam.allowedPolicyMemberDomains` | allows your account and Google service agents |
| `vertexai.allowedModels` | `$MODEL` (default `gemini-3.8-flash`) |
| `iam.managed.disableAccessPolicyBinding` | optional — only needed for the future **Track B** (managed Agent Runtime + Agent Gateway) path; not required for Steps 0–9 (**Track A** on Cloud Run) |

!!! warning "If something goes wrong"

    If a policy blocks you, note which one. Most labs get a folder-level exception. Your coding agent, or the lab's issue tracker, can help adapt the step.
