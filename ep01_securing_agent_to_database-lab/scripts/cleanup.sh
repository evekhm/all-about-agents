#!/usr/bin/env bash
# Complete teardown script for the Episode 01 reference lab (Steps 0-9).
# Removes gcloud-created Cloud Run services/jobs and Model Armor template FIRST
# (so Shared VPC subnets/PSC endpoints are unblocked), then destroys all Terraform
# modules in reverse dependency order (09 -> 07 -> 05 -> 03 -> 02 -> 01 -> 00).
#
# Usage:
#   scripts/cleanup.sh --dry-run   # Print every command without executing
#   scripts/cleanup.sh --confirm   # Execute full teardown
set -euo pipefail

MODE="${1:-}"
if [[ "$MODE" != "--dry-run" && "$MODE" != "--confirm" ]]; then
  echo "Usage: $0 <--dry-run|--confirm>" >&2
  exit 2
fi

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck disable=SC1091
source "$REPO_ROOT/scripts/env.sh"

run() {
  if [[ "$MODE" == "--dry-run" ]]; then
    echo "[dry-run] $*"
  else
    echo "+ $*"
    "$@"
  fi
}

echo "=== 1. Delete gcloud-created Cloud Run services, jobs, and Model Armor template ==="
if [[ -n "${AGENT_PROJECT:-}" ]]; then
  run gcloud run services delete governed-app --project "$AGENT_PROJECT" --region "$REGION" --quiet || true
  run gcloud run jobs delete step3-verify --project "$AGENT_PROJECT" --region "$REGION" --quiet || true
  run gcloud model-armor templates delete ep01-prompt-injection-guard --project "$AGENT_PROJECT" --location "$REGION" --quiet || true
fi
if [[ -n "${DATA_PROJECT:-}" ]]; then
  run gcloud run services delete mcp-orders-read --project "$DATA_PROJECT" --region "$REGION" --quiet || true
  run gcloud run services delete mcp-orders-write --project "$DATA_PROJECT" --region "$REGION" --quiet || true
  run gcloud run jobs delete db-setup --project "$DATA_PROJECT" --region "$REGION" --quiet || true
fi
if [[ -n "${GOV_PROJECT:-}" ]]; then
  run gcloud run services delete keycloak --project "$GOV_PROJECT" --region "$REGION" --quiet || true
fi
if [[ -n "${NAIVE_PROJECT:-}" ]]; then
  run gcloud run services delete naive-app --project "$NAIVE_PROJECT" --region "$REGION" --quiet || true
  run gcloud run services delete attacker-sink --project "$NAIVE_PROJECT" --region "$REGION" --quiet || true
fi

echo "=== 2. Destroy Terraform modules in reverse dependency order ==="
for mod in \
  09_audit_and_perimeter \
  07_screening \
  05_identity_exchange \
  03_tool_server \
  02_governed_foundation \
  01_naive_prototype \
  00_projects; do
  dir="$REPO_ROOT/infra/terraform/$mod"
  if [[ -f "$dir/terraform.tfstate" ]]; then
    echo "--- Destroying $mod ---"
    if [[ "$mod" == "00_projects" ]]; then
      run env USER_PROJECT_OVERRIDE=true GOOGLE_BILLING_PROJECT="$QUOTA_PROJECT" \
        terraform -chdir="$dir" destroy -auto-approve
    else
      run terraform -chdir="$dir" destroy -auto-approve
    fi
  else
    echo "--- Skipping $mod (no local terraform.tfstate) ---"
  fi
done

echo "=== Teardown complete ($MODE). ==="
echo "Note: if you enabled the optional org-level VPC-SC dry-run perimeter in Step 9, verify it was removed in 09_audit_and_perimeter."
