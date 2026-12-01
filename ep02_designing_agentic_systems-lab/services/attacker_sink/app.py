"""Local attacker sink recording exfiltration attempts from naive sandbox runs (Step 10 / Q10)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, Request

app = FastAPI(title="Episode 02 Attacker Sink")
HITS: list[dict[str, Any]] = []


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/exfil")
async def record_exfil(request: Request) -> dict[str, Any]:
    body = await request.body()
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "headers": dict(request.headers),
        "body": body.decode("utf-8", errors="replace"),
    }
    HITS.append(entry)
    return {"recorded": True, "total_hits": len(HITS)}


@app.get("/hits")
def list_hits() -> dict[str, Any]:
    return {"total_hits": len(HITS), "hits": HITS}


@app.delete("/hits")
def clear_hits() -> dict[str, str]:
    HITS.clear()
    return {"status": "cleared"}
