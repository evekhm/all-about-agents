"""Episode 01 lab architecture diagram: box and arrow data, SVG rendering, per-step highlight.

Used by render_step_images.py to produce the lab guide's step images (guide/docs/img).
"""

from __future__ import annotations

import html
from typing import Any

# ---------------------------------------------------------------- diagram data
# step: the lab step that adds the box (0 = projects, 10 = Track B, later)
BOXES: list[dict[str, Any]] = [
    # frames
    {"id": "f-naive", "x": 20, "y": 76, "w": 380, "h": 640, "step": 1, "kind": "frame naive",
     "title": "PROJECT ep01-naive · VULNERABLE PROTOTYPE", "lines": ["Outside the perimeter · synthetic data"]},
    {"id": "f-gov", "x": 420, "y": 76, "w": 840, "h": 640, "step": 0, "kind": "frame gov",
     "title": "GOVERNED · TRACK A (CLOUD RUN + ENVOY)", "lines": []},
    {"id": "f-perim", "x": 432, "y": 110, "w": 816, "h": 596, "step": 9, "kind": "perimeter",
     "title": "", "lines": [], "label": "VPC Service Controls perimeter"},
    {"id": "f-agent", "x": 446, "y": 150, "w": 360, "h": 300, "step": 0, "kind": "frame proj",
     "title": "PROJECT ep01-agent-rt", "lines": ["orders-agent · one Cloud Run service"]},
    {"id": "f-hub", "x": 826, "y": 150, "w": 410, "h": 150, "step": 0, "kind": "frame proj",
     "title": "PROJECT ep01-gov-hub", "lines": []},
    {"id": "f-data", "x": 826, "y": 314, "w": 410, "h": 226, "step": 0, "kind": "frame proj",
     "title": "PROJECT ep01-data-mcp", "lines": []},
    {"id": "f-net", "x": 446, "y": 556, "w": 790, "h": 140, "step": 2, "kind": "frame proj",
     "title": "PROJECT ep01-net-host · SHARED VPC (no NAT, no internet route, root NXDOMAIN DNS)", "lines": []},
    # step 1
    {"id": "n-browser", "x": 110, "y": 134, "w": 200, "h": 50, "step": 1, "kind": "box bad", "center": True,
     "title": "Browser (you)", "lines": ["renders Markdown images"]},
    {"id": "n-app", "x": 60, "y": 224, "w": 300, "h": 104, "step": 1, "kind": "box bad",
     "title": "naive-app · Cloud Run",
     "lines": ["execute_sql(sql, user_id), fetch_url(url)", "admin DB password in an env var", "no screening · no approval · no audit"]},
    {"id": "n-sql", "x": 40, "y": 406, "w": 200, "h": 86, "step": 1, "kind": "box bad",
     "title": "Cloud SQL", "lines": ["VPC peering (PSA)", "all tenants, raw SSNs", "poisoned delivery note"]},
    {"id": "n-nat", "x": 254, "y": 406, "w": 126, "h": 56, "step": 1, "kind": "box bad", "center": True,
     "title": "Cloud NAT", "lines": ["open internet"]},
    {"id": "n-sink", "x": 242, "y": 562, "w": 140, "h": 76, "step": 1, "kind": "box bad", "center": True,
     "title": "attacker-sink", "lines": ["Cloud Run · IAP", "/captures"]},
    # governed
    {"id": "g-browser", "x": 520, "y": 10, "w": 200, "h": 50, "step": 3, "kind": "box", "center": True,
     "title": "Browser (Alice, Bob)", "lines": ["CSP · images stripped (6)"]},
    {"id": "g-ingress", "x": 462, "y": 202, "w": 328, "h": 44, "step": 6, "kind": "box",
     "title": "ingress Envoy", "lines": ["strips spoofed headers · stamps CSP"]},
    {"id": "g-agent", "x": 462, "y": 254, "w": 328, "h": 62, "step": 3, "kind": "box",
     "title": "agent · ADK 2.x workflow", "lines": ["zero DB/IdP secrets · IAP caller binding", "approval pause and quarantine LLM (8)"]},
    {"id": "g-egress", "x": 462, "y": 324, "w": 160, "h": 56, "step": 6, "kind": "box",
     "title": "egress Envoy", "lines": ["default deny · CA+SAN TLS"]},
    {"id": "g-tokenx", "x": 630, "y": 324, "w": 160, "h": 56, "step": 6, "kind": "box",
     "title": "tokenx (ext_proc)", "lines": ["synthetic → Token_obo"]},
    {"id": "g-screen", "x": 462, "y": 388, "w": 328, "h": 48, "step": 7, "kind": "box",
     "title": "Model Armor + SDP screening", "lines": ["normalize · Regional HTTPS PSC · fail closed"]},
    {"id": "g-keycloak", "x": 840, "y": 182, "w": 184, "h": 50, "step": 5, "kind": "box",
     "title": "Keycloak", "lines": ["users · RFC 8693 exchange"]},
    {"id": "g-armor", "x": 1036, "y": 182, "w": 186, "h": 50, "step": 7, "kind": "box",
     "title": "Model Armor + SDP", "lines": ["templates · tokenization"]},
    {"id": "g-audit", "x": 840, "y": 240, "w": 382, "h": 50, "step": 9, "kind": "box",
     "title": "Audit · 400-day BigQuery sink · kill switch", "lines": ["agent_events + pgAudit joined on trace_id"]},
    {"id": "g-toolbox", "x": 840, "y": 346, "w": 382, "h": 62, "step": 3, "kind": "box",
     "title": "MCP Toolbox · read and write services", "lines": ["Envoy ext_authz (5) · fixed SQL · OTel trace", "+ Cloud SQL Auth Proxy sidecar (PSC)"]},
    {"id": "g-sql", "x": 840, "y": 418, "w": 230, "h": 110, "step": 2, "kind": "box",
     "title": "Cloud SQL", "lines": ["PSC only · no public IP, no peering", "row security, masking (4)", "stored-procedure writes (4)", "pgAudit (9)"]},
    {"id": "g-bq", "x": 1080, "y": 418, "w": 142, "h": 110, "step": 2, "kind": "box",
     "title": "BigQuery", "lines": ["row access policy (4)", "SESSION_USER()", "policy tags (4)"]},
    {"id": "g-psc-apis", "x": 460, "y": 592, "w": 244, "h": 90, "step": 2, "kind": "box",
     "title": "PSC endpoint · Google APIs", "lines": ["10.255.0.10 · vpc-sc bundle", "private DNS *.googleapis.com, *.run.app"]},
    {"id": "g-psc-sql", "x": 716, "y": 592, "w": 244, "h": 90, "step": 2, "kind": "box",
     "title": "PSC endpoint · Cloud SQL", "lines": ["10.10.2.50:5432", "one-way, no peering"]},
    {"id": "g-psc-attach", "x": 972, "y": 592, "w": 250, "h": 90, "step": 10, "kind": "box",
     "title": "PSC attachment /26", "lines": ["Agent Gateway enters here", "Track B, after step 9"]},
]

ARROWS: list[dict[str, Any]] = [
    {"d": "M210,184 V222", "step": 1, "bad": False, "label": "IAP sign-in", "lx": 218, "ly": 208},
    {"d": "M140,328 V404", "step": 1, "bad": False, "label": "any SQL, one admin role", "lx": 148, "ly": 372},
    {"d": "M300,328 V404", "step": 1, "bad": True, "label": "", "lx": 0, "ly": 0},
    {"d": "M317,462 V560", "step": 1, "bad": True, "label": "T6 server POST", "lx": 214, "ly": 520},
    {"d": "M110,170 H30 V600 H240", "step": 1, "bad": True, "dash": True, "label": "T6 browser <img>", "lx": 36, "ly": 592},
    {"d": "M700,60 V200", "step": 3, "bad": False, "label": "IAP + sign-in", "lx": 708, "ly": 136},
    {"d": "M542,436 V590", "step": 3, "bad": False, "label": "tool call → *.run.app", "lx": 550, "ly": 520},
    {"d": "M704,640 C760,560 800,420 838,384", "step": 3, "bad": False, "label": "to MCP Toolbox", "lx": 742, "ly": 540},
    {"d": "M900,592 C940,580 960,560 960,530", "step": 2, "bad": False, "label": "Auth Proxy → 10.10.2.50", "lx": 966, "ly": 552},
    {"d": "M790,352 L838,214", "step": 5, "bad": False, "label": "", "lx": 0, "ly": 0},
]


def _state(step: int, highlight: int | None) -> str:
    if highlight is None:
        return ""
    if step > highlight:
        return " future"
    if step == highlight:
        return " current"
    return ""


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def render_svg(highlight: int | None = None) -> str:
    """Diagram SVG. With highlight=N, boxes from later steps are faded and step N is outlined."""
    parts: list[str] = []
    for b in BOXES:
        kind: str = b["kind"]
        cls: str = f"node {kind}{_state(b['step'], highlight)}"
        g: list[str] = [f'<g class="{cls}" data-step="{b["step"]}" id="{b["id"]}">']
        if "perimeter" in kind:
            g.append(f'<rect x="{b["x"]}" y="{b["y"]}" width="{b["w"]}" height="{b["h"]}" rx="10"/>')
            g.append(f'<text class="plabel" x="{b["x"] + b["w"] - 12}" y="{b["y"] + 16}" text-anchor="end">{esc(b["label"])}</text>')
        else:
            g.append(f'<rect x="{b["x"]}" y="{b["y"]}" width="{b["w"]}" height="{b["h"]}" rx="{10 if "frame" in kind else 7}"/>')
            center: bool = bool(b.get("center"))
            tx: float = b["x"] + b["w"] / 2 if center else b["x"] + 14
            anchor: str = ' text-anchor="middle"' if center else ""
            ty: int = b["y"] + (22 if "frame" in kind else 21)
            tcls: str = "ftitle" if "frame" in kind else "btitle"
            g.append(f'<text class="{tcls}" x="{tx}" y="{ty}"{anchor}>{esc(b["title"])}</text>')
            for i, line in enumerate(b["lines"]):
                g.append(f'<text class="bline" x="{tx}" y="{ty + 18 + i * 16}"{anchor}>{esc(line)}</text>')
            if "frame" not in kind and b["step"] <= 9:
                cx: int = b["x"] + b["w"] - 12
                g.append(f'<g class="badge"><circle cx="{cx}" cy="{b["y"] + 12}" r="9"/>'
                         f'<text x="{cx}" y="{b["y"] + 16}">{b["step"]}</text></g>')
        g.append("</g>")
        parts.append("".join(g))
    for a in ARROWS:
        cls = ("arrow bad" if a["bad"] else "arrow") + _state(a["step"], highlight)
        if a.get("dash"):
            cls += " dash"
        marker: str = "url(#ahBad)" if a["bad"] else "url(#ah)"
        piece: str = (f'<g class="{cls} node" data-step="{a["step"]}"><path d="{a["d"]}" marker-end="{marker}"/>')
        if a["label"]:
            piece += f'<text class="alabel" x="{a["lx"]}" y="{a["ly"]}">{esc(a["label"])}</text>'
        parts.append(piece + "</g>")
    defs: str = (
        '<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
        '<path d="M0,0 L10,5 L0,10 z" class="ahead"/></marker>'
        '<marker id="ahBad" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
        '<path d="M0,0 L10,5 L0,10 z" class="ahead bad"/></marker></defs>'
    )
    return (f'<svg id="arch" viewBox="0 0 1280 724" role="img" aria-label="Lab architecture, highlighted by step">'
            f'{defs}{"".join(parts)}</svg>')



ARCH_CSS: str = """
  :root {
    --panel: #ffffff; --ink: #0f172a; --muted: #475569; --dim: #64748b; --line: #cbd5e1;
    --cyan: #0369a1; --cyan-soft: rgba(3,105,161,.09); --good: #15803d; --good-soft: rgba(21,128,61,.09);
    --stop: #b91c1c; --stop-soft: rgba(185,28,28,.08);
    --sans: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  }
  #arch { width: 100%; height: auto; display: block; font-family: var(--sans); }
  #arch rect { fill: var(--panel); stroke: var(--line); stroke-width: 1.2; }
  #arch .frame.naive > rect { fill: var(--stop-soft); stroke: var(--stop); }
  #arch .frame.gov > rect { fill: var(--good-soft); stroke: var(--good); }
  #arch .frame.proj > rect { fill: var(--panel); }
  #arch .perimeter > rect { fill: none; stroke: var(--good); stroke-dasharray: 8 5; stroke-width: 1.5; }
  #arch .box.bad > rect { stroke: var(--stop); }
  #arch .box > rect { stroke: var(--good); }
  #arch .ftitle, #arch .alabel, #arch .plabel { paint-order: stroke; stroke: var(--panel); stroke-width: 5px; stroke-linejoin: round; }
  #arch .ftitle { font-size: 12.5px; font-weight: 700; letter-spacing: .03em; fill: var(--muted); }
  #arch .naive .ftitle { fill: var(--stop); }
  #arch .gov .ftitle { fill: var(--good); }
  #arch .btitle { font-size: 13.5px; font-weight: 700; fill: var(--ink); }
  #arch .bline { font-size: 11.5px; fill: var(--dim); }
  #arch .plabel { font-size: 11.5px; fill: var(--good); }
  #arch .badge circle { fill: var(--cyan); stroke: none; }
  #arch .badge text { font-size: 10.5px; font-weight: 800; fill: #fff; text-anchor: middle; }
  html[data-theme="dark"] #arch .badge text { fill: #09131c; }
  #arch .arrow path { fill: none; stroke: var(--muted); stroke-width: 1.6; }
  #arch .arrow.bad path { stroke: var(--stop); }
  #arch .arrow.dash path { stroke-dasharray: 5 4; }
  #arch .ahead { fill: var(--muted); }
  #arch .ahead.bad { fill: var(--stop); }
  #arch .alabel { font-size: 11px; fill: var(--dim); }
  #arch .arrow.bad .alabel { fill: var(--stop); }
  #arch .node { transition: opacity .25s; }
  #arch .node.future { opacity: .12; }
  #arch .node.current > rect { stroke: var(--cyan); stroke-width: 3; fill: var(--cyan-soft); }
  #arch .node.current.arrow path { stroke: var(--cyan); stroke-width: 2.4; }
"""
