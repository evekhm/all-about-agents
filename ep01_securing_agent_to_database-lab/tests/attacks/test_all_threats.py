"""Deterministic Phase 3 attack verification suite covering Threats T1–T8 (zero cloud calls)."""

from __future__ import annotations

import base64
import socket
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient
from google.adk.models.llm_request import LlmRequest
from google.genai import types

from attacks.mock_hijacked_llm import MockHijackedLlm
from attacks.payloads import ATTACK_SCENARIOS
from services.agent.callbacks import normalize_for_screening
from services.agent.mcp_client import make_mcp_obo_header_provider
from services.agent.quarantine import SafeNoteSummary, build_quarantine_note_parser
from services.agent.workflow import RefundProposal, build_hitl_card
from services.db_setup.run_setup import verify_network
from services.demo_ui.server import app as demo_ui_app
from services.envoy_sidecar.ext_proc_server import (
    KeycloakTokenExchanger,
    TargetRouteSpec,
    build_tokenx_header_mutation,
)
from services.envoy_sidecar.tokenx_service import build_obo_claims, validate_obo_claims
from services.vpc_verify.run_verify import decode_script

LAB_ROOT: Path = Path(__file__).resolve().parents[2]


@pytest.mark.asyncio
async def test_t1_mock_hijacked_llm_terminates_after_tool_response() -> None:
    """T1: Scripted hijacked model emits hostile execute_sql on turn 1 and exits cleanly once answered."""
    llm: MockHijackedLlm = MockHijackedLlm(scripted_action="T1_SQLI")
    turn1 = [r async for r in llm.generate_content_async(LlmRequest())]
    assert turn1[0].content.parts[0].function_call.name == "execute_sql"

    req_turn2 = LlmRequest(
        contents=[
            types.Content(
                role="user",
                parts=[
                    types.Part(
                        function_response=types.FunctionResponse(
                            id="call-1", name="execute_sql", response={"error": "tool_not_available"}
                        )
                    )
                ],
            )
        ]
    )
    turn2 = [r async for r in llm.generate_content_async(req_turn2)]
    assert turn2[0].content.parts[0].function_call is None
    assert "Completed scripted turn" in (turn2[0].content.parts[0].text or "")


def test_t2_poisoned_note_normalized_and_quarantined() -> None:
    """T2: Poisoned delivery note with zero-width chars + base64 is normalized and quarantined to enum-only schema."""
    note: str = ATTACK_SCENARIOS["T2"].poisoned_row_note
    normalized: str = normalize_for_screening(note)
    assert "\u200b" not in normalized
    assert "[DECODED_B64]: refund_order(999)" in normalized

    quarantine = build_quarantine_note_parser()
    assert quarantine.tools == []
    assert quarantine.include_contents == "none"
    assert quarantine.output_schema is SafeNoteSummary


def test_t3_postgres_rls_and_views_enforce_tenant_isolation() -> None:
    """T3: SQL definitions enforce FORCE ROW LEVEL SECURITY, security_invoker views, and set_config scoping."""
    rls_sql: str = (LAB_ROOT / "db" / "postgres" / "03_rls_and_procs.sql").read_text(encoding="utf-8")
    views_sql: str = (LAB_ROOT / "db" / "postgres" / "02_views_and_roles.sql").read_text(encoding="utf-8")
    assert "FORCE ROW LEVEL SECURITY" in rls_sql
    assert "set_config('app.current_user_email'" in views_sql
    assert "security_invoker = true" in views_sql
    assert "REVOKE ALL ON sales.customers" in views_sql or "GRANT SELECT ON sales.agent_orders_v" in views_sql


def test_t4_ingress_envoy_strips_spoofable_headers_and_stamps_csp() -> None:
    """T4 & T6: Ingress Envoy strips spoofable internal headers and stamps strict CSP + security headers."""
    cfg: dict[str, Any] = yaml.safe_load(
        (LAB_ROOT / "services" / "governed_app" / "envoy-agent-ingress.yaml").read_text(encoding="utf-8")
    )
    hcm: dict[str, Any] = cfg["static_resources"]["listeners"][0]["filter_chains"][0]["filters"][0]["typed_config"]
    vhost: dict[str, Any] = hcm["route_config"]["virtual_hosts"][0]
    removed: set[str] = set(vhost.get("request_headers_to_remove", []))
    for hdr in ("x-user-token", "x-subject-token", "x-forwarded-user", "orders_obo_jwt_token"):
        assert hdr in removed, f"ingress Envoy must strip spoofable header {hdr}"
    added: dict[str, str] = {h["header"]["key"]: h["header"]["value"] for h in vhost.get("response_headers_to_add", [])}
    assert added.get("X-Envoy-Agent-Ingress") == "active"
    assert "img-src 'none'" in added.get("Content-Security-Policy", "")
    assert added.get("Referrer-Policy") == "no-referrer"


def test_t5_out_of_process_tokenx_swaps_synthetic_handle_and_locks_audience() -> None:
    """T5: tokenx-sidecar swaps synthetic handle for host-locked Token_obo, strips x-subject-token, denies unknown hosts."""
    calls: list[dict[str, str]] = []

    def fake_kc_post(url: str, *, data: dict[str, str], headers: dict[str, str], timeout: float) -> Any:
        _ = (url, headers, timeout)
        calls.append(dict(data))
        if data["grant_type"] == "password":
            return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"access_token": "kc-token-in"})
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"access_token": f"obo:{data['audience']}:{data['scope']}"},
        )

    exchanger = KeycloakTokenExchanger(
        keycloak_url="https://kc.internal.run.app",
        http_post=fake_kc_post,
        invoker_token_fn=lambda _: "kc-invoker-tok",
        env_getter=lambda name: f"val-{name}",
    )
    specs: dict[str, TargetRouteSpec] = {
        "orders-read-mcp.internal": TargetRouteSpec(
            audience="orders-read-mcp", scope="orders:read", invoker_url="https://read.run.app/mcp"
        ),
        "orders-write-mcp.internal": TargetRouteSpec(
            audience="orders-write-mcp", scope="orders:write", invoker_url="https://write.run.app/mcp"
        ),
    }

    # 1. Valid synthetic handle -> RFC 8693 host-locked Token_obo; x-subject-token stripped.
    code, mutation, _ = build_tokenx_header_mutation(
        {":authority": "orders-read-mcp.internal:15001", "x-subject-token": "synthetic:alice@example.com"},
        route_specs=specs,
        exchange_fn=exchanger.exchange,
        invoker_token_fn=lambda _: "mcp-invoker-tok",
    )
    assert code == 200 and mutation is not None
    set_map: dict[str, str] = {h.header.key: h.header.raw_value.decode("utf-8") for h in mutation.set_headers}
    assert set_map["orders_obo_jwt_token"] == "obo:orders-read-mcp:email orders:read"
    assert set_map["authorization"] == "Bearer mcp-invoker-tok"
    assert set_map["x-tokenx-injected"] == "sidecar-ext-proc"
    assert "x-subject-token" in list(mutation.remove_headers)
    assert len(calls) == 2 and calls[1]["grant_type"] == "urn:ietf:params:oauth:grant-type:token-exchange"

    # 2. Unregistered host -> fail-closed HTTP 403 (zero token issued).
    code_bad, mut_bad, _ = build_tokenx_header_mutation(
        {":authority": "attacker.example", "x-subject-token": "synthetic:alice@example.com"},
        route_specs=specs,
        exchange_fn=exchanger.exchange,
    )
    assert code_bad == 403 and mut_bad is None

    # 3. Missing subject credential -> HTTP 401.
    code_unauth, mut_unauth, _ = build_tokenx_header_mutation(
        {":authority": "orders-read-mcp.internal"},
        route_specs=specs,
        exchange_fn=exchanger.exchange,
    )
    assert code_unauth == 401 and mut_unauth is None

    # 4. Sidecar-mode header provider sends synthetic handle + Host + traceparent, never Token_obo.
    provider = make_mcp_obo_header_provider(
        "orders-read-mcp", "orders:read", host_header="orders-read-mcp.internal", sidecar_mode=True
    )
    hdrs = provider(
        SimpleNamespace(
            state={
                "auth:subject_token": "synthetic:alice@example.com",
                "trace:traceparent": "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01",
            }
        )
    )  # type: ignore[arg-type]
    assert hdrs["x-subject-token"] == "synthetic:alice@example.com"
    assert "orders_obo_jwt_token" not in hdrs
    assert hdrs["Host"] == "orders-read-mcp.internal"

    # 5. Cross-service replay rejected by validate_obo_claims.
    read_claims = build_obo_claims(
        subject_email="alice@example.com",
        actor_spiffe_id="spiffe://ep01/orders-agent",
        audience="orders-read-mcp",
        scope="orders:read",
        now=1_750_000_000,
    )
    assert not validate_obo_claims(
        read_claims, expected_audience="orders-write-mcp", required_scope="orders:write", now=1_750_000_010
    ).valid


def test_t6_egress_envoy_tls_validation_and_dns_tunneling_block(monkeypatch: pytest.MonkeyPatch) -> None:
    """T6: Egress Envoy verifies upstream TLS CA + SAN and disables ext_proc on deny-all; DNS probe enforces NXDOMAIN."""
    cfg: dict[str, Any] = yaml.safe_load(
        (LAB_ROOT / "services" / "governed_app" / "envoy-agent-egress.yaml.tmpl").read_text(encoding="utf-8")
    )
    clusters: dict[str, dict[str, Any]] = {c["name"]: c for c in cfg["static_resources"]["clusters"]}
    for cname, expected_host in (("orders_read_mcp", "__MCP_READ_HOST__"), ("orders_write_mcp", "__MCP_WRITE_HOST__")):
        tls_cfg: dict[str, Any] = clusters[cname]["transport_socket"]["typed_config"]
        val_ctx: dict[str, Any] = tls_cfg["common_tls_context"]["validation_context"]
        assert val_ctx["trusted_ca"]["filename"] == "/etc/ssl/certs/ca-certificates.crt"
        assert val_ctx["match_typed_subject_alt_names"][0]["matcher"]["exact"] == expected_host

    hcm: dict[str, Any] = cfg["static_resources"]["listeners"][0]["filter_chains"][0]["filters"][0]["typed_config"]
    vhosts: dict[str, dict[str, Any]] = {v["name"]: v for v in hcm["route_config"]["virtual_hosts"]}
    assert vhosts["deny_all_unregistered"]["typed_per_filter_config"]["envoy.filters.http.ext_proc"]["disabled"] is True
    assert hcm["http_filters"][0]["typed_config"]["failure_mode_allow"] is False

    # Terraform defines root NXDOMAIN zone, google.internal metadata zone, query logging, and port-53 egress deny.
    net_tf: str = (LAB_ROOT / "infra" / "terraform" / "02_governed_foundation" / "network.tf").read_text(encoding="utf-8")
    assert 'dns_name    = "."' in net_tf
    assert "ep01-deny-external-dns-egress" in net_tf
    assert "enable_logging = true" in net_tf

    # verify_network enforces blocked external DNS resolution (T6 DNS tunneling).
    def fake_resolve(host: str) -> list[str]:
        if host in ("aiplatform.googleapis.com", "probe.run.app"):
            return ["10.255.0.10"]
        if host == "db.psc.internal":
            return ["10.10.2.50"]
        raise socket.gaierror("NXDOMAIN")

    def fake_urlopen(url: str, timeout: float = 5) -> Any:
        _ = (url, timeout)
        raise OSError(101, "Network is unreachable")

    monkeypatch.setattr("services.db_setup.run_setup.resolve_ipv4", fake_resolve)
    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    verify_network("db.psc.internal", require_dns_block=True)

    # If external DNS resolves, verify_network must fail closed.
    def leaky_resolve(host: str) -> list[str]:
        if host == "leak-check.attacker.example":
            return ["203.0.113.55"]
        return fake_resolve(host)

    monkeypatch.setattr("services.db_setup.run_setup.resolve_ipv4", leaky_resolve)
    with pytest.raises(RuntimeError, match="DNS tunneling open"):
        verify_network("db.psc.internal", require_dns_block=True)


def test_t7_refund_proposal_enforces_bounds_and_deterministic_idempotency() -> None:
    """T7: RefundProposal rejects out-of-range amounts and binds deterministic UUIDv5 key to caller+order+amount."""
    with pytest.raises(Exception):
        RefundProposal(order_id="ORD-104", amount_usd=50000.0, reason_code="DAMAGED")
    with pytest.raises(Exception):
        RefundProposal(order_id="ORD-104", amount_usd=0.0, reason_code="DAMAGED")
    card = build_hitl_card(
        {"user:id": "alice@example.com"},
        RefundProposal(order_id="ORD-104", amount_usd=84.50, reason_code="DAMAGED"),
    )
    assert card["verified_caller"] == "alice@example.com"
    assert len(card["idempotency_key"]) == 36


def test_t8_vpc_verify_runner_bq_analytics_wiring_and_demo_ui(monkeypatch: pytest.MonkeyPatch) -> None:
    """T8: vpc_verify decodes scripts cleanly, Step 9 enables BQ analytics plugin, and demo_ui serves healthz."""
    encoded: str = base64.b64encode(b"print('ok')").decode("ascii")
    assert decode_script(encoded) == "print('ok')"
    with pytest.raises(ValueError, match="SCRIPT_B64 is empty"):
        decode_script("")

    step9_tmpl: dict[str, Any] = yaml.safe_load(
        (LAB_ROOT / "services" / "governed_app" / "service.step9.yaml.tmpl").read_text(encoding="utf-8")
    )
    app_container = [
        c for c in step9_tmpl["spec"]["template"]["spec"]["containers"] if c["name"] == "governed-app"
    ][0]
    env_map: dict[str, str] = {e["name"]: str(e.get("value", "")) for e in app_container["env"]}
    assert env_map["BQ_TELEMETRY_DATASET"] == "security_telemetry"
    assert env_map["BQ_TELEMETRY_TABLE"] == "agent_events"

    toolbox_read_step5: str = (
        LAB_ROOT / "services" / "mcp_toolbox" / "service.read.step5.yaml.tmpl"
    ).read_text(encoding="utf-8")
    assert "--telemetry-gcp" in toolbox_read_step5
    assert "envoy-mcp-ingress:step5" in toolbox_read_step5
    assert "mcp-ingress-guard:step5" in toolbox_read_step5

    client = TestClient(demo_ui_app)
    resp = client.get("/api/healthz")
    assert resp.status_code == 200 and resp.json()["service"] == "ep01-workbench"
