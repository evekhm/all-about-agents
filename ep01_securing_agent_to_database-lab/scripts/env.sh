#!/usr/bin/env bash
# Load .env and all available Terraform outputs + Cloud Run URLs into the current shell.
# Usage: source scripts/env.sh
# Safe to source at any step — outputs from modules not yet applied are skipped cleanly.

_LAB_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ ! -f "$_LAB_ROOT/.env" ]]; then
  echo "Missing $_LAB_ROOT/.env — copy .env.example to .env first." >&2
  return 1 2>/dev/null || exit 1
fi

set -a
# shellcheck disable=SC1091
source "$_LAB_ROOT/.env"
set +a

export MODEL="${MODEL:-gemini-3.8-flash}"

_tf_out() {
  local mod="$1" key="$2"
  local dir="$_LAB_ROOT/infra/terraform/$mod"
  if [[ -f "$dir/terraform.tfstate" ]]; then
    terraform -chdir="$dir" output -raw "$key" 2>/dev/null || true
  fi
}

export NET_PROJECT="$(_tf_out 02_governed_foundation net_host_project_id)"
export DATA_PROJECT="$(_tf_out 02_governed_foundation data_mcp_project_id)"
export DATA_REPO="$(_tf_out 02_governed_foundation data_mcp_image_repo)"
export CONN_NAME="$(_tf_out 02_governed_foundation cloudsql_connection_name)"
export CLOUDSQL_CONN="$CONN_NAME"
export READ_USER="$(_tf_out 02_governed_foundation toolbox_read_iam_user)"
export WRITE_USER="$(_tf_out 02_governed_foundation toolbox_write_iam_user)"
export GOV_PROJECT="$(_tf_out 05_identity_exchange gov_project_id)"
export GOV_REPO="$(_tf_out 05_identity_exchange gov_image_repo)"
export KEYCLOAK_SA="$(_tf_out 05_identity_exchange keycloak_sa)"
export AGENT_REPO="$(_tf_out 03_tool_server agent_image_repo)"
export ORDERS_AGENT_SA="$(_tf_out 03_tool_server orders_agent_sa)"
export TOOLBOX_READ_SA="$(_tf_out 03_tool_server toolbox_read_sa)"
export TOOLBOX_WRITE_SA="$(_tf_out 03_tool_server toolbox_write_sa)"
export OIDC_PUBKEY_SECRET="$(_tf_out 03_tool_server step3_oidc_pubkey_secret)"
export AGENT_PROJECT="$(_tf_out 07_screening agent_project_id)"
export MODEL_ARMOR_TEMPLATE="$(_tf_out 07_screening model_armor_template_name)"
export MODEL_ARMOR_CA_SECRET="$(_tf_out 07_screening model_armor_psc_ca_secret)"
export IAP_JWT_AUDIENCE="${IAP_JWT_AUDIENCE:-}"

if [[ -z "$AGENT_PROJECT" && -f "$_LAB_ROOT/infra/terraform/00_projects/terraform.tfstate" ]]; then
  export AGENT_PROJECT="$(terraform -chdir="$_LAB_ROOT/infra/terraform/00_projects" output -json project_ids 2>/dev/null | python3 -c 'import sys,json; print(json.load(sys.stdin).get("agent_runtime",""))' 2>/dev/null || true)"
fi
if [[ -z "$GOV_PROJECT" && -f "$_LAB_ROOT/infra/terraform/00_projects/terraform.tfstate" ]]; then
  export GOV_PROJECT="$(terraform -chdir="$_LAB_ROOT/infra/terraform/00_projects" output -json project_ids 2>/dev/null | python3 -c 'import sys,json; print(json.load(sys.stdin).get("gov_hub",""))' 2>/dev/null || true)"
fi
if [[ -f "$_LAB_ROOT/infra/terraform/00_projects/terraform.tfstate" ]]; then
  export NAIVE_PROJECT="$(terraform -chdir="$_LAB_ROOT/infra/terraform/00_projects" output -json project_ids 2>/dev/null | python3 -c 'import sys,json; print(json.load(sys.stdin).get("naive",""))' 2>/dev/null || true)"
fi

if [[ -n "$GOV_PROJECT" ]]; then
  export KEYCLOAK_URL="$(gcloud run services describe keycloak --project "$GOV_PROJECT" --region "$REGION" --format 'value(status.url)' 2>/dev/null || true)"
fi
if [[ -n "$DATA_PROJECT" ]]; then
  _r_url="$(gcloud run services describe mcp-orders-read --project "$DATA_PROJECT" --region "$REGION" --format 'value(status.url)' 2>/dev/null || true)"
  _w_url="$(gcloud run services describe mcp-orders-write --project "$DATA_PROJECT" --region "$REGION" --format 'value(status.url)' 2>/dev/null || true)"
  [[ -n "$_r_url" ]] && export MCP_READ_URL="${_r_url}/mcp" && export MCP_READ_HOST="${_r_url#https://}"
  [[ -n "$_w_url" ]] && export MCP_WRITE_URL="${_w_url}/mcp" && export MCP_WRITE_HOST="${_w_url#https://}"
fi
if [[ -n "$AGENT_PROJECT" ]]; then
  export GOVERNED_URL="$(gcloud run services describe governed-app --project "$AGENT_PROJECT" --region "$REGION" --format 'value(status.url)' 2>/dev/null || true)"
fi
if [[ -n "${NAIVE_PROJECT:-}" ]]; then
  export SINK_URL="$(gcloud run services describe attacker-sink --project "$NAIVE_PROJECT" --region "$REGION" --format 'value(status.url)' 2>/dev/null || true)"
  export NAIVE_URL="$(gcloud run services describe naive-app --project "$NAIVE_PROJECT" --region "$REGION" --format 'value(status.url)' 2>/dev/null || true)"
fi

echo "Loaded lab environment (REGION=$REGION, MODEL=$MODEL)."
