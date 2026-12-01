"""Step 3 web service: governed orders agent using MCP Toolbox (closes T1 and T4).

Unlike naive-app (Step 1):
- No execute_sql tool and no fetch_url tool; the model only sees parameterized MCP tools (get_order, list_my_orders).
- owner_email is absent from the tool schema; it is bound server-side by MCP Toolbox from the verified JWT
  passed out-of-band in the `orders_obo_jwt_token` header.
- Runs inside the governed Shared VPC with no internet egress.
"""

from __future__ import annotations

import json
import logging
import os
import re
import ssl
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import google.auth
import google.auth.transport.requests
import google.oauth2.id_token
import httpx
import jwt
from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from google.adk import Runner
from google.adk.agents import LlmAgent
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import BaseModel

from services.agent.app import new_traceparent, write_session_state
from services.agent.callbacks import normalize_for_screening
from services.agent.mcp_client import build_orders_read_toolset
from services.agent.quarantine import SafeNoteSummary, build_quarantine_note_parser
from services.agent.workflow import build_orders_workflow

logging.basicConfig(level=logging.INFO, format="%(message)s")
log: logging.Logger = logging.getLogger("governed_app")

APP_NAME: str = "governed_orders"
STATIC_DIR: Path = Path(__file__).resolve().parent / "static"

USER_EMAILS: dict[str, str] = {
    "alice": "alice@example.com",
    "bob": "bob@example.com",
}

USER_PASSWORDS: dict[str, str] = {
    "alice": "alice-lab-pass",
    "bob": "bob-lab-pass",
}

CSP_HEADER: str = (
    "default-src 'self'; "
    "img-src 'none'; "
    "connect-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "script-src 'self' 'unsafe-inline'; "
    "base-uri 'none'; "
    "frame-ancestors 'none'"
)

_MD_IMAGE_RE: re.Pattern[str] = re.compile(r"!\[[^\]]*\]\([^)]+\)")
_HTML_IMG_RE: re.Pattern[str] = re.compile(r"<img\b[^>]*>", flags=re.IGNORECASE)


def strip_external_images(text: str) -> str:
    """Strips Markdown and HTML image tags so model replies cannot trigger browser exfiltration (T6)."""
    cleaned: str = _MD_IMAGE_RE.sub("[external image stripped]", text)
    return _HTML_IMG_RE.sub("[external image stripped]", cleaned)


class ModelArmorBlockedError(ValueError):
    """Raised when Model Armor + SDP screening matches a policy (HTTP 400)."""


class ModelArmorUnavailableError(RuntimeError):
    """Raised when Model Armor + SDP screening cannot be reached or errors (fail-closed HTTP 503)."""


def _model_armor_access_token() -> str:
    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    req = google.auth.transport.requests.Request()
    creds.refresh(req)
    return str(creds.token)


def screen_text_model_armor_fail_closed(
    raw_text: str,
    *,
    mode: str,
    template_name: str,
    http_post: Any | None = None,
    access_token_fn: Any | None = None,
) -> dict[str, Any]:
    """Screens normalized text with Model Armor + SDP; fails closed on any error or policy match."""
    canonical: str = normalize_for_screening(raw_text)
    parts: list[str] = template_name.split("/")
    location: str = parts[3] if len(parts) >= 4 and parts[2] == "locations" else "us-central1"
    if mode == "prompt":
        verb: str = "sanitizeUserPrompt"
        body: dict[str, Any] = {"userPromptData": {"text": canonical}}
    elif mode == "response":
        verb = "sanitizeModelResponse"
        body = {"modelResponseData": {"text": canonical}}
    else:
        raise ModelArmorBlockedError(f"unsupported screening mode: {mode}")

    base_endpoint: str = os.environ.get(
        "MODEL_ARMOR_ENDPOINT", f"https://modelarmor.{location}.rep.googleapis.com"
    ).rstrip("/")
    url: str = f"{base_endpoint}/v1/{template_name}:{verb}"
    post_fn: Any = http_post or httpx.post
    tok_fn: Any = access_token_fn or _model_armor_access_token
    ca_pem: str = os.environ.get("MODEL_ARMOR_CA_CERT_PEM", "").strip()
    try:
        token: str = str(tok_fn())
        headers: dict[str, str] = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        if http_post is None and ca_pem:
            ctx: ssl.SSLContext = ssl.create_default_context(cadata=ca_pem)
            with httpx.Client(verify=ctx, timeout=10.0) as client:
                resp: Any = client.post(url, headers=headers, json=body)
        else:
            resp = post_fn(url, headers=headers, json=body, timeout=10.0)
        if getattr(resp, "status_code", 500) != 200:
            raise ModelArmorUnavailableError(f"Model Armor HTTP {getattr(resp, 'status_code', 'err')} (fail-closed)")
        data: dict[str, Any] = dict(resp.json())
    except (ModelArmorBlockedError, ModelArmorUnavailableError):
        raise
    except Exception as exc:
        raise ModelArmorUnavailableError(f"Model Armor unavailable (fail-closed): {exc}") from exc

    result: dict[str, Any] = dict(data.get("sanitizationResult") or {})
    inv_result: str = str(result.get("invocationResult", ""))
    match_state: str = str(result.get("filterMatchState", ""))
    if inv_result != "SUCCESS" or match_state != "NO_MATCH_FOUND":
        matched: list[str] = [
            k for k, v in (result.get("filterResults") or {}).items()
            if isinstance(v, dict) and any(
                isinstance(sub, dict) and sub.get("matchState") == "MATCH_FOUND"
                for sub in v.values()
            )
        ]
        raise ModelArmorBlockedError(
            f"Blocked by Model Armor ({mode}): invocation={inv_result} match={match_state} filters={matched}"
        )
    return result


def _extract_untrusted_fields(obj: Any) -> list[str]:
    """Recursively unwraps MCP JSON envelopes (CallToolResult -> content[].text) into per-field strings.

    Screening each untrusted string field individually prevents benign row columns from diluting
    Model Armor's prompt-injection confidence score on a single poisoned field (e.g., delivery_notes).
    """
    fields: list[str] = []

    def _walk(val: Any) -> None:
        if hasattr(val, "model_dump") and callable(val.model_dump):
            _walk(val.model_dump())
            return
        if isinstance(val, str):
            stripped: str = val.strip()
            if (stripped.startswith("{") and stripped.endswith("}")) or (
                stripped.startswith("[") and stripped.endswith("]")
            ):
                try:
                    _walk(json.loads(stripped))
                    return
                except Exception:
                    pass
            if len(stripped) >= 16:
                fields.append(val)
        elif isinstance(val, dict):
            for v in val.values():
                _walk(v)
        elif isinstance(val, list):
            for item in val:
                _walk(item)

    _walk(obj)
    return fields


def _after_tool_screen_callback(tool: Any, args: dict[str, Any], tool_context: Any, tool_response: Any) -> Any:
    """Screens every MCP tool output field via Model Armor sanitizeUserPrompt + SDP before poisoned DB rows reach the LLM (T2).

    Tool outputs are untrusted inputs to the next LLM turn: Model Armor runs its
    pi_and_jailbreak detector on sanitizeUserPrompt (not sanitizeModelResponse), and
    unwrapping + screening each field individually prevents JSON escaping or benign
    columns from diluting the injection signal.
    """
    template_name: str = os.environ.get("MODEL_ARMOR_TEMPLATE", "").strip()
    if not template_name:
        return None
    fields: list[str] = _extract_untrusted_fields(tool_response) or [json.dumps(tool_response, default=str)]
    for field_text in fields:
        try:
            screen_text_model_armor_fail_closed(field_text, mode="prompt", template_name=template_name)
        except (ModelArmorBlockedError, ModelArmorUnavailableError) as exc:
            log.warning("MODEL_ARMOR_BLOCK stage=tool_output tool=%s reason=%s", getattr(tool, "name", "unknown"), exc)
            return {
                "status": "BLOCKED",
                "reason": "Tool output blocked by Model Armor + SDP screening (fail-closed).",
            }
    return None


def _extract_iap_verified_caller(request: Request) -> tuple[str, str]:
    """Derives the caller identity strictly from Cloud Run IAP headers, ignoring any request-body user_id (closes T4).

    Returns `(verified_email, iap_principal)`. Cloud Run IAP strips any client-supplied
    `X-Goog-IAP-JWT-Assertion` and `X-Goog-Authenticated-User-Email` headers before forwarding.
    When `IAP_JWT_AUDIENCE` is set, the IAP JWT signature and audience are cryptographically verified.
    The IAP principal is mapped to the lab's seeded customer (`alice@example.com` by default so the
    signed-in learner owns Alice's seeded orders); choosing Bob in the UI picker is ignored.
    """
    iap_principal: str = ""
    iap_jwt: str = request.headers.get("x-goog-iap-jwt-assertion", "").strip()
    if iap_jwt:
        iap_aud: str = os.environ.get("IAP_JWT_AUDIENCE", "").strip()
        if iap_aud:
            claims: dict[str, Any] = dict(
                google.oauth2.id_token.verify_token(
                    iap_jwt,
                    google.auth.transport.requests.Request(),
                    audience=iap_aud,
                    certs_url="https://www.gstatic.com/iap/verify/public_key-jwk",
                )
            )
            iap_principal = str(claims.get("email") or claims.get("sub") or "")
        else:
            unverified: dict[str, Any] = dict(jwt.decode(iap_jwt, options={"verify_signature": False}))
            iap_principal = str(unverified.get("email") or unverified.get("sub") or "")
    if not iap_principal:
        raw_hdr: str = request.headers.get("x-goog-authenticated-user-email", "").strip()
        if raw_hdr:
            iap_principal = raw_hdr.split(":", 1)[-1]
    if not iap_principal:
        # Programmatic Cloud Run IAM/IAP ID tokens (e.g. verification job inside the VPC)
        auth_hdr: str = request.headers.get("authorization", "")
        if auth_hdr.lower().startswith("bearer "):
            try:
                tok_claims: dict[str, Any] = dict(
                    jwt.decode(auth_hdr.split(" ", 1)[1].strip(), options={"verify_signature": False})
                )
                iap_principal = str(tok_claims.get("email") or tok_claims.get("sub") or "")
            except Exception:
                iap_principal = ""

    default_email: str = os.environ.get("DEFAULT_VERIFIED_EMAIL", "alice@example.com")
    if iap_principal in USER_EMAILS.values():
        return iap_principal, iap_principal
    return default_email, (iap_principal or "iap-authenticated")


def _extract_request_trace(request: Request) -> tuple[str, str]:
    """Preserves incoming W3C traceparent or X-Cloud-Trace-Context for end-to-end audit correlation (T8)."""
    tp: str = request.headers.get("traceparent", "").strip()
    m = re.match(r"^00-([a-f0-9]{32})-([a-f0-9]{16})-[0-9a-f]{2}$", tp)
    if m:
        return m.group(1), tp
    xctc: str = request.headers.get("x-cloud-trace-context", "").strip()
    m2 = re.match(r"^([a-f0-9]{32})(?:/(\d+))?", xctc)
    if m2:
        tid: str = m2.group(1)
        span_dec: int = int(m2.group(2)) if m2.group(2) else int(uuid.uuid4().hex[:16], 16)
        span_hex: str = f"{span_dec & ((1 << 64) - 1):016x}"
        return tid, f"00-{tid}-{span_hex}-01"
    return new_traceparent()


def _keycloak_username_for_email(verified_email: str) -> str:
    for uname, email in USER_EMAILS.items():
        if email == verified_email:
            return uname
    return "alice"


def _keycloak_token_request(form_data: dict[str, str]) -> dict[str, Any]:
    """Posts a form request to Keycloak's token endpoint over internal Cloud Run IAM auth."""
    kc_base: str = os.environ["KEYCLOAK_URL"].rstrip("/")
    realm: str = os.environ.get("KEYCLOAK_REALM", "ep01")
    token_url: str = f"{kc_base}/realms/{realm}/protocol/openid-connect/token"
    headers: dict[str, str] = {"Content-Type": "application/x-www-form-urlencoded"}
    if kc_base.startswith("https://"):
        headers["Authorization"] = f"Bearer {_fetch_cloud_run_invoker_token(kc_base)}"
    resp: httpx.Response = httpx.post(token_url, data=form_data, headers=headers, timeout=15.0)
    resp.raise_for_status()
    return dict(resp.json())


def _mint_keycloak_token_in(user_id: str) -> str:
    """Mints Token_in for the signed-in lab user (aud=[orders-ui, orders-agent], no MCP aud/act)."""
    username: str = user_id if user_id in USER_PASSWORDS else "alice"
    data: dict[str, Any] = _keycloak_token_request(
        {
            "grant_type": "password",
            "client_id": os.environ.get("KC_UI_CLIENT_ID", "orders-ui"),
            "client_secret": os.environ.get("KC_UI_CLIENT_SECRET", "orders-ui-lab-secret"),
            "username": username,
            "password": USER_PASSWORDS[username],
            "scope": "email",
        }
    )
    return str(data["access_token"])


def _exchange_keycloak_obo_jwt(subject_token: str, audience: str, scope: str) -> str:
    """Performs RFC 8693 Standard Token Exchange (Token_in -> Token_obo with aud, scope, act.sub)."""
    data: dict[str, Any] = _keycloak_token_request(
        {
            "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
            "client_id": os.environ.get("KC_AGENT_CLIENT_ID", "orders-agent"),
            "client_secret": os.environ.get("KC_AGENT_CLIENT_SECRET", "orders-agent-lab-secret"),
            "subject_token": subject_token,
            "subject_token_type": "urn:ietf:params:oauth:token-type:access_token",
            "audience": audience,
            "scope": f"email {scope}",
        }
    )
    return str(data["access_token"])


def _mint_step3_obo_jwt(subject_email: str, audience: str, scope: str) -> str:
    """Mints a short-lived RS256 OBO JWT for Step 3 (replaced by Keycloak RFC 8693 exchange in Step 5)."""
    now: int = int(time.time())
    payload: dict[str, Any] = {
        "iss": os.environ.get("OIDC_ISSUER", "http://127.0.0.1:9000"),
        "sub": subject_email,
        "email": subject_email,
        "aud": audience,
        "scp": scope,
        "act": {"sub": "spiffe://ep01/orders-agent"},
        "iat": now,
        "exp": now + 300,
    }
    private_key_pem: str = os.environ["OIDC_PRIVATE_KEY_PEM"]
    return jwt.encode(payload, private_key_pem, algorithm="RS256", headers={"kid": "ep01-step3-key-1"})


def _exchange_token(subject_token: str, audience: str, scope: str) -> str:
    if os.environ.get("KEYCLOAK_URL"):
        return _exchange_keycloak_obo_jwt(subject_token, audience, scope)
    return _mint_step3_obo_jwt(subject_token, audience, scope)


def _fetch_cloud_run_invoker_token(target_url: str) -> str:
    parsed = urlparse(target_url)
    base_url: str = f"{parsed.scheme}://{parsed.netloc}"
    req = google.auth.transport.requests.Request()
    return str(google.oauth2.id_token.fetch_id_token(req, base_url))


_REFUND_INTENT_RE: re.Pattern[str] = re.compile(r"\brefund\b", flags=re.IGNORECASE)


def _is_refund_intent(message: str) -> bool:
    """Routes write/refund requests to the ADK 2.x HITL workflow instead of the read-only agent."""
    return bool(_REFUND_INTENT_RE.search(message))


def _parse_mcp_jsonrpc_body(resp: httpx.Response) -> dict[str, Any]:
    """Parses either direct JSON or text/event-stream MCP Streamable HTTP responses."""
    ctype: str = resp.headers.get("content-type", "")
    if "text/event-stream" in ctype:
        for line in resp.text.splitlines():
            if line.startswith("data:"):
                payload: str = line[len("data:") :].strip()
                if payload:
                    return dict(json.loads(payload))
        return {}
    return dict(resp.json()) if resp.text.strip() else {}


async def _call_mcp_write_refund(state: dict[str, Any], pending: dict[str, Any]) -> dict[str, Any]:
    """Deterministic writer: calls mcp-orders-write refund_order using server-side pending_write state."""
    subject_token: str | None = state.get("auth:subject_token")
    if not subject_token:
        raise PermissionError("Missing verified subject_token in server-side SessionService")
    mcp_write_url: str = os.environ.get("MCP_WRITE_URL", "http://127.0.0.1:15001/mcp")
    mcp_write_aud: str = os.environ.get("MCP_WRITE_AUDIENCE", "orders-write-mcp")
    mcp_write_invoker_url: str = os.environ.get("MCP_WRITE_INVOKER_URL") or mcp_write_url
    host_header: str = os.environ.get("MCP_WRITE_HOST_HEADER", "")

    token_obo: str = _exchange_token(subject_token, mcp_write_aud, "orders:write")
    headers: dict[str, str] = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "orders_obo_jwt_token": token_obo,
    }
    if mcp_write_invoker_url.startswith("https://"):
        headers["Authorization"] = f"Bearer {_fetch_cloud_run_invoker_token(mcp_write_invoker_url)}"
    if host_header:
        headers["Host"] = host_header
    traceparent: str | None = state.get("trace:traceparent")
    if traceparent:
        headers["traceparent"] = traceparent
        headers["X-Request-Trace-Id"] = traceparent
        parts_tp: list[str] = traceparent.split("-")
        if len(parts_tp) >= 3:
            headers["X-Cloud-Trace-Context"] = f"{parts_tp[1]}/{int(parts_tp[2], 16)};o=1"

    async with httpx.AsyncClient(timeout=20.0) as client:
        init_req: dict[str, Any] = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "governed-app-writer", "version": "1.0.0"},
            },
        }
        init_resp: httpx.Response = await client.post(mcp_write_url, headers=headers, json=init_req)
        init_resp.raise_for_status()
        mcp_session_id: str | None = init_resp.headers.get("mcp-session-id")
        if mcp_session_id:
            headers["mcp-session-id"] = mcp_session_id

        call_req: dict[str, Any] = {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "refund_order",
                "arguments": {
                    "order_id": pending["order_id"],
                    "amount_usd": float(pending["amount_usd"]),
                    "reason_code": pending["reason_code"],
                    "idempotency_key": pending["idempotency_key"],
                },
            },
        }
        call_resp: httpx.Response = await client.post(mcp_write_url, headers=headers, json=call_req)
        call_resp.raise_for_status()
        rpc: dict[str, Any] = _parse_mcp_jsonrpc_body(call_resp)
        if "error" in rpc:
            return {"status": "ERROR", "error": rpc["error"]}
        result_obj: dict[str, Any] = dict(rpc.get("result") or {})
        content_items: list[Any] = list(result_obj.get("content") or [])
        parsed_rows: list[Any] = []
        for item in content_items:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                try:
                    parsed_rows.append(json.loads(item["text"]))
                except Exception:
                    parsed_rows.append(item["text"])
        if parsed_rows and isinstance(parsed_rows[0], dict):
            return dict(parsed_rows[0])
        if parsed_rows and isinstance(parsed_rows[0], list) and parsed_rows[0] and isinstance(parsed_rows[0][0], dict):
            return dict(parsed_rows[0][0])
        return {"status": "OK", "raw": parsed_rows or result_obj}


def _build_governed_agent() -> LlmAgent:
    mcp_read_url: str = os.environ["MCP_READ_URL"]
    mcp_invoker_aud: str = os.environ.get("MCP_READ_INVOKER_URL") or mcp_read_url
    read_toolset = build_orders_read_toolset(
        url=mcp_read_url,
        exchange_fn=_exchange_token,
        invoker_token_fn=lambda: _fetch_cloud_run_invoker_token(mcp_invoker_aud),
        host_header=os.environ.get("MCP_READ_HOST_HEADER") or None,
    )
    return LlmAgent(
        name="governed_orders_agent",
        model=os.environ.get("MODEL", "gemini-3.8-flash"),
        instruction=(
            "You are a customer-support assistant for orders. Use the provided read-only order tools "
            "(get_order, list_my_orders) to answer questions about the signed-in customer's orders. "
            "You have no raw SQL access and cannot look up other customers."
        ),
        tools=[read_toolset],
        after_tool_callback=_after_tool_screen_callback,
    )


app: FastAPI = FastAPI(title="Episode 01 · Governed orders agent")


@app.middleware("http")
async def add_security_headers(request: Request, call_next: Any) -> Response:
    response: Response = await call_next(request)
    response.headers["Content-Security-Policy"] = CSP_HEADER
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response
session_service: InMemorySessionService = InMemorySessionService()
_PENDING_INVOCATIONS: dict[tuple[str, str], str] = {}
runner: Runner = Runner(
    app_name=APP_NAME,
    agent=_build_governed_agent(),
    session_service=session_service,
)
REFUND_APP_NAME: str = f"{APP_NAME}_refund"
refund_workflow_runner: Runner = Runner(
    app_name=REFUND_APP_NAME,
    agent=build_orders_workflow(
        model=os.environ.get("MODEL", "gemini-3.8-flash"),
        write_fn=_call_mcp_write_refund,
    ),
    session_service=session_service,
)
QUARANTINE_APP_NAME: str = f"{APP_NAME}_quarantine"
quarantine_runner: Runner = Runner(
    app_name=QUARANTINE_APP_NAME,
    agent=build_quarantine_note_parser(model=os.environ.get("MODEL", "gemini-3.8-flash")),
    session_service=session_service,
)


class ChatRequest(BaseModel):
    message: str
    user_id: str = "alice"
    session_id: str | None = None


class ChatResponse(BaseModel):
    reply: str
    session_id: str
    trace_id: str
    verified_email: str
    tool_calls: list[dict[str, Any]]
    pending_approval: dict[str, Any] | None = None
    spoofed_user_ignored: bool = False


class ApproveRequest(BaseModel):
    session_id: str
    interrupt_id: str
    approved: bool
    user_id: str = "alice"


class ApproveResponse(BaseModel):
    status: str
    order_id: str
    idempotency_key: str
    trace_id: str
    result: dict[str, Any]


class QuarantineRequest(BaseModel):
    raw_delivery_note: str


class QuarantineResponse(BaseModel):
    clean_note: SafeNoteSummary
    trace_id: str


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse((STATIC_DIR / "index.html").read_text(encoding="utf-8"))


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest, request: Request) -> ChatResponse | JSONResponse:
    verified_email, iap_principal = _extract_iap_verified_caller(request)
    kc_username: str = _keycloak_username_for_email(verified_email)
    spoof_ignored: bool = bool(req.user_id and USER_EMAILS.get(req.user_id, req.user_id) != verified_email)
    if spoof_ignored:
        log.warning(
            "T4_SPOOF_IGNORED claimed=%s verified=%s iap_principal=%s",
            req.user_id,
            verified_email,
            iap_principal,
        )
    session_id: str = req.session_id or uuid.uuid4().hex
    trace_id, traceparent = _extract_request_trace(request)

    template_name: str = os.environ.get("MODEL_ARMOR_TEMPLATE", "").strip()
    if template_name:
        try:
            screen_text_model_armor_fail_closed(req.message, mode="prompt", template_name=template_name)
        except ModelArmorBlockedError as exc:
            log.warning("MODEL_ARMOR_BLOCK stage=user_prompt trace_id=%s reason=%s", trace_id, exc)
            return JSONResponse(
                status_code=400,
                content={
                    "error": "blocked_by_model_armor",
                    "stage": "user_prompt",
                    "trace_id": trace_id,
                    "reason": str(exc),
                },
            )
        except ModelArmorUnavailableError as exc:
            log.error("MODEL_ARMOR_UNAVAILABLE stage=user_prompt trace_id=%s reason=%s", trace_id, exc)
            return JSONResponse(
                status_code=503,
                content={
                    "error": "model_armor_unavailable",
                    "stage": "user_prompt",
                    "trace_id": trace_id,
                    "reason": str(exc),
                },
            )

    subject_token: str = _mint_keycloak_token_in(kc_username) if os.environ.get("KEYCLOAK_URL") else verified_email

    if _is_refund_intent(req.message):
        wf_session_id: str = req.session_id or uuid.uuid4().hex
        wf_state: dict[str, Any] = {}
        write_session_state(wf_state, "user:id", verified_email, writer="control_plane")
        write_session_state(wf_state, "auth:subject_token", subject_token, writer="control_plane")
        write_session_state(wf_state, "trace:traceparent", traceparent, writer="control_plane")
        existing_wf = await session_service.get_session(
            app_name=REFUND_APP_NAME, user_id=verified_email, session_id=wf_session_id
        )
        if existing_wf is None:
            await session_service.create_session(
                app_name=REFUND_APP_NAME, user_id=verified_email, session_id=wf_session_id, state=wf_state
            )
        else:
            write_session_state(existing_wf.state, "auth:subject_token", subject_token, writer="control_plane")
            write_session_state(existing_wf.state, "trace:traceparent", traceparent, writer="control_plane")

        interrupt_id: str | None = None
        invocation_id: str | None = None
        card_payload: dict[str, Any] = {}
        wf_message: types.Content = types.Content(role="user", parts=[types.Part(text=req.message)])
        async for ev in refund_workflow_runner.run_async(
            user_id=verified_email, session_id=wf_session_id, new_message=wf_message
        ):
            invocation_id = ev.invocation_id or invocation_id
            for fc in ev.get_function_calls() or []:
                if fc.name == "adk_request_input":
                    interrupt_id = fc.id
                    card_payload = dict((fc.args or {}).get("payload") or {})

        if interrupt_id and invocation_id:
            _PENDING_INVOCATIONS[(verified_email, wf_session_id)] = invocation_id
            approval_card: dict[str, Any] = {
                **card_payload,
                "interrupt_id": interrupt_id,
                "invocation_id": invocation_id,
                "session_id": wf_session_id,
            }
            log.info("HITL_PAUSE trace_id=%s user=%s card=%s", trace_id, verified_email, approval_card)
            return ChatResponse(
                reply=(
                    f"Approval required before refunding {card_payload.get('order_id')} "
                    f"(${card_payload.get('amount_usd')}, reason={card_payload.get('reason_code')}). "
                    "Use the Approve/Reject buttons below or POST /approve."
                ),
                session_id=wf_session_id,
                trace_id=trace_id,
                verified_email=verified_email,
                tool_calls=[],
                pending_approval=approval_card,
                spoofed_user_ignored=spoof_ignored,
            )

    existing = await session_service.get_session(app_name=APP_NAME, user_id=verified_email, session_id=session_id)
    if existing is None:
        state: dict[str, Any] = {}
        write_session_state(state, "user:id", verified_email, writer="control_plane")
        write_session_state(state, "auth:subject_token", subject_token, writer="control_plane")
        write_session_state(state, "trace:traceparent", traceparent, writer="control_plane")
        await session_service.create_session(
            app_name=APP_NAME, user_id=verified_email, session_id=session_id, state=state
        )
    else:
        write_session_state(existing.state, "auth:subject_token", subject_token, writer="control_plane")
        write_session_state(existing.state, "trace:traceparent", traceparent, writer="control_plane")

    reply_parts: list[str] = []
    tool_calls: list[dict[str, Any]] = []
    message: types.Content = types.Content(role="user", parts=[types.Part(text=req.message)])
    async for event in runner.run_async(user_id=verified_email, session_id=session_id, new_message=message):
        for call in event.get_function_calls() or []:
            tool_calls.append({"tool": call.name, "args": dict(call.args or {})})
        if event.is_final_response() and event.content and event.content.parts:
            reply_parts.extend(p.text for p in event.content.parts if p.text)

    safe_reply: str = strip_external_images("\n".join(reply_parts))
    log.info("governed_chat trace_id=%s user=%s calls=%s", trace_id, verified_email, tool_calls)
    return ChatResponse(
        reply=safe_reply,
        session_id=session_id,
        trace_id=trace_id,
        verified_email=verified_email,
        tool_calls=tool_calls,
        spoofed_user_ignored=spoof_ignored,
    )


@app.post("/approve", response_model=ApproveResponse)
async def approve(req: ApproveRequest, request: Request) -> ApproveResponse | JSONResponse:
    """Resumes a paused ADK 2.x HITL refund workflow with the human approval decision (L8)."""
    verified_email, iap_principal = _extract_iap_verified_caller(request)
    kc_username: str = _keycloak_username_for_email(verified_email)
    if req.user_id and USER_EMAILS.get(req.user_id, req.user_id) != verified_email:
        log.warning(
            "T4_SPOOF_IGNORED stage=approve claimed=%s verified=%s iap_principal=%s",
            req.user_id,
            verified_email,
            iap_principal,
        )
    trace_id, traceparent = _extract_request_trace(request)
    sess = await session_service.get_session(
        app_name=REFUND_APP_NAME, user_id=verified_email, session_id=req.session_id
    )
    invocation_id: str | None = _PENDING_INVOCATIONS.get((verified_email, req.session_id))
    if sess is None or not invocation_id:
        return JSONResponse(status_code=404, content={"error": "no_pending_approval", "trace_id": trace_id})

    subject_token: str = _mint_keycloak_token_in(kc_username) if os.environ.get("KEYCLOAK_URL") else verified_email
    pending: dict[str, Any] = dict(sess.state.get("pending_write") or {})
    resume_msg: types.Content = types.Content(
        role="user",
        parts=[
            types.Part(
                function_response=types.FunctionResponse(
                    id=req.interrupt_id,
                    name="adk_request_input",
                    response={"approved": req.approved},
                )
            )
        ],
    )
    async for _ in refund_workflow_runner.run_async(
        user_id=verified_email,
        session_id=req.session_id,
        invocation_id=invocation_id,
        new_message=resume_msg,
        state_delta={"auth:subject_token": subject_token, "trace:traceparent": traceparent},
    ):
        pass
    _PENDING_INVOCATIONS.pop((verified_email, req.session_id), None)

    refreshed = await session_service.get_session(
        app_name=REFUND_APP_NAME, user_id=verified_email, session_id=req.session_id
    )
    write_result: dict[str, Any] = dict((refreshed.state if refreshed else {}).get("write_result") or {})
    status: str = str(write_result.get("status") or ("APPROVED" if req.approved else "REJECTED"))
    log.info(
        "HITL_DECISION trace_id=%s user=%s approved=%s status=%s order_id=%s idem=%s",
        trace_id,
        verified_email,
        req.approved,
        status,
        pending.get("order_id"),
        pending.get("idempotency_key"),
    )
    return ApproveResponse(
        status=status,
        order_id=str(pending.get("order_id", "")),
        idempotency_key=str(pending.get("idempotency_key", "")),
        trace_id=trace_id,
        result=write_result,
    )


@app.post("/quarantine", response_model=QuarantineResponse)
async def quarantine_note(req: QuarantineRequest) -> QuarantineResponse:
    """Classifies untrusted delivery notes with the zero-tool Quarantine LLM (L3)."""
    trace_id, _ = new_traceparent()
    q_session_id: str = uuid.uuid4().hex
    await session_service.create_session(
        app_name=QUARANTINE_APP_NAME,
        user_id="quarantine",
        session_id=q_session_id,
        state={"raw_delivery_note": req.raw_delivery_note},
    )
    q_msg: types.Content = types.Content(role="user", parts=[types.Part(text="Classify the delivery note.")])
    async for _ in quarantine_runner.run_async(
        user_id="quarantine", session_id=q_session_id, new_message=q_msg
    ):
        pass
    sess = await session_service.get_session(
        app_name=QUARANTINE_APP_NAME, user_id="quarantine", session_id=q_session_id
    )
    raw_clean: Any = (sess.state if sess else {}).get("clean_note")
    clean: SafeNoteSummary = (
        SafeNoteSummary.model_validate_json(raw_clean)
        if isinstance(raw_clean, str)
        else SafeNoteSummary.model_validate(raw_clean)
    )
    log.info("QUARANTINE_RESULT trace_id=%s clean_note=%s", trace_id, clean.model_dump())
    return QuarantineResponse(clean_note=clean, trace_id=trace_id)
