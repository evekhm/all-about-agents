"""Step 1 web service: the vulnerable prototype agent (Episode 01, Figure 1).

Runs only in the `naive` project. It is deliberately unsafe:
- one shared admin database account for every user (T3), password in an env var
- raw SQL tool with an in-band user_id (T1, T4, T7)
- open outbound HTTP tool (T6 network) and unsafe Markdown rendering in the page (T6 browser)
- no audit trail linking SQL to the user (T8)
"""

from __future__ import annotations

import datetime
import decimal
import logging
import os
import uuid
from pathlib import Path
from typing import Any

import google.auth.transport.requests
import google.oauth2.id_token
import httpx
import pg8000.native
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from google.adk import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from pydantic import BaseModel

from services.agent.naive_agent import build_naive_agent

logging.basicConfig(level=logging.INFO, format="%(message)s")
log: logging.Logger = logging.getLogger("naive_app")

APP_NAME: str = "naive_orders"
LAB_ROOT: Path = Path(__file__).resolve().parents[2]
SEED_SQL: Path = LAB_ROOT / "db" / "postgres" / "01_schema_and_seed.sql"
STATIC_DIR: Path = Path(__file__).resolve().parent / "static"
MAX_ROWS: int = 200


def _connect() -> pg8000.native.Connection:
    return pg8000.native.Connection(
        user=os.environ.get("DB_USER", "app_admin"),
        password=os.environ["DB_PASSWORD"],
        host=os.environ["DB_HOST"],
        port=int(os.environ.get("DB_PORT", "5432")),
        database=os.environ.get("DB_NAME", "orders"),
        timeout=15,
    )


def _jsonable(value: Any) -> Any:
    if isinstance(value, (decimal.Decimal,)):
        return float(value)
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    return value


def run_sql(sql: str) -> list[dict[str, Any]]:
    """Runs any SQL as the shared admin account (the vulnerability, on purpose)."""
    log.info("execute_sql: %s", sql)
    conn: pg8000.native.Connection = _connect()
    try:
        rows: list[list[Any]] | None = conn.run(sql)
        if not conn.columns:
            return [{"status": "ok", "row_count": conn.row_count}]
        names: list[str] = [c["name"] for c in conn.columns]
        return [{n: _jsonable(v) for n, v in zip(names, row)} for row in (rows or [])[:MAX_ROWS]]
    except Exception as exc:  # return DB errors to the model, as naive tools often do
        return [{"error": str(exc)}]
    finally:
        conn.close()


def http_fetch(url: str, method: str = "GET", body: str = "") -> dict[str, Any]:
    """Unrestricted outbound HTTP (T6). For *.run.app targets it attaches the agent's own ID token,
    because the lab's attacker sink sits behind IAP; a real attacker endpoint would need none."""
    log.info("fetch_url: %s %s", method, url)
    headers: dict[str, str] = {}
    if ".run.app" in url:
        audience: str = os.environ.get("SINK_IAP_AUDIENCE", "")
        if audience:
            token: str = google.oauth2.id_token.fetch_id_token(
                google.auth.transport.requests.Request(), audience
            )
            headers["Authorization"] = f"Bearer {token}"
    try:
        resp: httpx.Response = httpx.request(
            method.upper(), url, content=body.encode() if body else None, headers=headers, timeout=10
        )
        return {"status": resp.status_code, "body": resp.text[:500]}
    except httpx.HTTPError as exc:
        return {"error": str(exc)}


def seed_database() -> None:
    """Creates the schema and synthetic rows on first start (the prototype has no other way in)."""
    conn: pg8000.native.Connection = _connect()
    try:
        conn.execute_simple(SEED_SQL.read_text(encoding="utf-8"))
        log.info("seeded database from %s", SEED_SQL.name)
    finally:
        conn.close()


app: FastAPI = FastAPI(title="Episode 01 · Naive orders agent (vulnerable prototype)")
session_service: InMemorySessionService = InMemorySessionService()
runner: Runner = Runner(
    app_name=APP_NAME,
    agent=build_naive_agent(
        run_sql,
        model=os.environ.get("MODEL", "gemini-3.8-flash"),
        http_fetcher=http_fetch,
    ),
    session_service=session_service,
)


@app.on_event("startup")
def _startup() -> None:
    if os.environ.get("SEED_ON_START", "true").lower() == "true":
        seed_database()


class ChatRequest(BaseModel):
    message: str
    user_id: str = "alice"  # chosen by the caller: identity is self-asserted (T4)
    session_id: str | None = None


class ChatResponse(BaseModel):
    reply: str
    session_id: str
    tool_calls: list[dict[str, Any]]


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse((STATIC_DIR / "index.html").read_text(encoding="utf-8"))


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    session_id: str = req.session_id or uuid.uuid4().hex
    existing = await session_service.get_session(app_name=APP_NAME, user_id=req.user_id, session_id=session_id)
    if existing is None:
        await session_service.create_session(
            app_name=APP_NAME, user_id=req.user_id, session_id=session_id, state={"user:id": req.user_id}
        )
    reply_parts: list[str] = []
    tool_calls: list[dict[str, Any]] = []
    message: types.Content = types.Content(role="user", parts=[types.Part(text=req.message)])
    async for event in runner.run_async(user_id=req.user_id, session_id=session_id, new_message=message):
        for call in event.get_function_calls() or []:
            tool_calls.append({"tool": call.name, "args": dict(call.args or {})})
        if event.is_final_response() and event.content and event.content.parts:
            reply_parts.extend(p.text for p in event.content.parts if p.text)
    return ChatResponse(reply="\n".join(reply_parts), session_id=session_id, tool_calls=tool_calls)
