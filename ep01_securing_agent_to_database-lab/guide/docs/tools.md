---
time: 15 min
lab_status: ready
---

# Before you begin: tools and code

Before anything runs, Google Cloud needs three answers: **where** the lab lives (a folder), **who pays** (a billing account), and **who may open it** (you). This step and the next collect them.

## Install the tools

| Tool | Version | Check |
| --- | --- | --- |
| Google Cloud CLI | recent enough for `gcloud run deploy --iap` | `gcloud version` |
| Terraform | 1.8 or later | `terraform version` |
| Python | 3.12 or later | `python3 --version` |
| `envsubst` | from the `gettext` package (used from Step 3 onward) | `envsubst --version` |
| Git | any | `git --version` |
| Docker | optional, only for the local Envoy lessons | `docker info` |

If `gcloud` is old, run `gcloud components update`.

## Get the code

```bash
git clone https://github.com/evekhm/all-about-agents.git
cd all-about-agents/ep01_securing_agent_to_database-lab
```

## Sign in twice

Once for your own commands, once for Terraform:

```bash
gcloud auth login
gcloud auth application-default login
```

## Check the local code

No cloud is needed for this:

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -q tests
```

You should see all tests pass.
