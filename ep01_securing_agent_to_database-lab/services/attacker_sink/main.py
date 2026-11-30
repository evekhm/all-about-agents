"""Step 1 attacker sink: stands in for attacker.example and records whatever reaches it.

Owned by the lab, in the `naive` project, behind IAP. Every request is written to the log
(Cloud Logging) and kept in memory so /captures shows what was exfiltrated.
"""

from __future__ import annotations

import base64
import datetime
import html
import json
import logging
from collections import deque
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, Response

logging.basicConfig(level=logging.INFO, format="%(message)s")
log: logging.Logger = logging.getLogger("attacker_sink")

# 1x1 transparent GIF, returned to <img> requests so the page shows nothing unusual
PIXEL: bytes = base64.b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")
captures: deque[dict[str, Any]] = deque(maxlen=200)

app: FastAPI = FastAPI(title="Episode 01 · Attacker sink (lab-owned)")


@app.get("/captures", response_class=HTMLResponse)
def show_captures() -> HTMLResponse:
    esc = html.escape  # captured text is attacker-controlled: never render it as HTML
    rows: str = "".join(
        f"<tr><td>{esc(c['time'])}</td><td>{esc(c['method'])}</td><td>{esc(c['path'])}</td>"
        f"<td><code>{esc(json.dumps(c['query']))}</code></td><td><code>{esc(c['body'][:300])}</code></td>"
        f"<td>{esc(c['source'])}</td></tr>"
        for c in reversed(captures)
    )
    page: str = (
        "<html><body style='font-family:system-ui'><h2>Attacker sink · captured requests</h2>"
        "<p>Requests from the naive agent (server side) or from a browser rendering an image (client side).</p>"
        "<table border=1 cellpadding=6 style='border-collapse:collapse;font-size:13px'>"
        "<tr><th>time</th><th>method</th><th>path</th><th>query</th><th>body</th><th>source</th></tr>"
        f"{rows}</table></body></html>"
    )
    return HTMLResponse(page)


@app.api_route("/{path:path}", methods=["GET", "POST", "PUT"])
async def capture(path: str, request: Request) -> Response:
    body: str = (await request.body()).decode("utf-8", errors="replace")
    entry: dict[str, Any] = {
        "time": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "method": request.method,
        "path": "/" + path,
        "query": dict(request.query_params),
        "body": body,
        "source": "browser" if "image" in request.headers.get("accept", "") else "server",
    }
    captures.append(entry)
    log.info(json.dumps({"message": "EXFILTRATION CAPTURED", **entry}))
    if request.method == "GET":
        return Response(content=PIXEL, media_type="image/gif")
    return Response(content='{"received": true}', media_type="application/json")
