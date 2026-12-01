#!/usr/bin/env bash
# Emergency kill switch for Episode 01 lab (L9 / T8).
# Revokes or restores roles/run.invoker for orders-agent-sa on the data-mcp project,
# immediately cutting off all agent calls to mcp-orders-read and mcp-orders-write.
#
# Usage:
#   scripts/kill_switch.sh apply
#   scripts/kill_switch.sh revert
set -euo pipefail

ACTION="${1:-}"
if [[ "$ACTION" != "apply" && "$ACTION" != "revert" ]]; then
  echo "Usage: $0 <apply|revert>" >&2
  exit 2
fi

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
set -a
# shellcheck disable=SC1091
source "$REPO_ROOT/.env"
set +a

DATA_PROJECT="$(terraform -chdir="$REPO_ROOT/infra/terraform/02_governed_foundation" output -raw data_mcp_project_id)"
ORDERS_AGENT_SA="$(terraform -chdir="$REPO_ROOT/infra/terraform/03_tool_server" output -raw orders_agent_sa)"

if [[ "$ACTION" == "apply" ]]; then
  echo "KILL SWITCH APPLY: revoking roles/run.invoker for $ORDERS_AGENT_SA on project $DATA_PROJECT..."
  gcloud projects remove-iam-policy-binding "$DATA_PROJECT" \
    --member "serviceAccount:$ORDERS_AGENT_SA" \
    --role "roles/run.invoker" \
    --quiet >/dev/null
else
  echo "KILL SWITCH REVERT: restoring roles/run.invoker for $ORDERS_AGENT_SA on project $DATA_PROJECT..."
  gcloud projects add-iam-policy-binding "$DATA_PROJECT" \
    --member "serviceAccount:$ORDERS_AGENT_SA" \
    --role "roles/run.invoker" \
    --quiet >/dev/null
fi

echo "KILL SWITCH $ACTION COMPLETE."
