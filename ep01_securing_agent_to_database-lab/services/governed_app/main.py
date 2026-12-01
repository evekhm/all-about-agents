"""Step 3 web service: governed orders agent using MCP Toolbox (closes T1 and T4).

Unlike naive-app (Step 1):
- No execute_sql tool and no fetch_url tool; the model only sees parameterized MCP tools (get_order, list_my_orders).
- owner_email is absent from the tool schema; it is bound server-side by MCP Toolbox from the verified JWT
  passed out-of-band in the `orders_obo_jwt_token` header.
- Runs inside the governed Shared VPC with no internet egress.
"""

from __future__ import annotations

import logging
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import google.auth.transport.requests
import google.oauth2.id_token
import httpx
import jwt
from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse
from google.adk import Runner
from google.adk.agents import LlmAgent
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import BaseModel

from services.agent.app import new_traceparent, write_session_state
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
async def chat(req: ChatRequest) -> ChatResponse:
    verified_email: str = USER_EMAILS.get(req.user_id, "alice@example.com")
    session_id: str = req.session_id or uuid.uuid4().hex
    trace_id, traceparent = new_traceparent()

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
