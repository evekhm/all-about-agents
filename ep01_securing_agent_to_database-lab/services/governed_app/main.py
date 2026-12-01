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
    """Raised when Model Armor + SDP screening matches a policy or fails closed."""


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
            raise ModelArmorBlockedError(f"Model Armor HTTP {getattr(resp, 'status_code', 'err')} (fail-closed)")
        data: dict[str, Any] = dict(resp.json())
    except ModelArmorBlockedError:
        raise
    except Exception as exc:
        raise ModelArmorBlockedError(f"Model Armor unavailable (fail-closed): {exc}") from exc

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
        except ModelArmorBlockedError as exc:
            log.warning("MODEL_ARMOR_BLOCK stage=tool_output tool=%s reason=%s", getattr(tool, "name", "unknown"), exc)
            return {
                "status": "BLOCKED",
                "reason": "Tool output blocked by Model Armor + SDP screening (fail-closed).",
            }
    return None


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
runner: Runner = Runner(
    app_name=APP_NAME,
    agent=_build_governed_agent(),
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


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse((STATIC_DIR / "index.html").read_text(encoding="utf-8"))


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse | JSONResponse:
    verified_email: str = USER_EMAILS.get(req.user_id, "alice@example.com")
    session_id: str = req.session_id or uuid.uuid4().hex
    trace_id, traceparent = new_traceparent()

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

    subject_token: str = _mint_keycloak_token_in(req.user_id) if os.environ.get("KEYCLOAK_URL") else verified_email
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
    )
