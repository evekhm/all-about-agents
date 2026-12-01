"""Builds ep01_securing_agent_to_database-lab/index.html: the lab guide as one self-contained page.

The content comes from the same Markdown pages that Zensical builds into the docs site (guide/docs/*.md),
in the order of the nav in guide/zensical.toml. This page adds the clickable architecture diagram,
"done" checkboxes and copy buttons. Run from the lab root:

    .venv/bin/python docs/build_lab_page.py
"""

from __future__ import annotations

import html
import json
import re
import sys
import tomllib
from pathlib import Path
from typing import Any

import markdown

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lab_diagram  # noqa: E402

LAB_ROOT: Path = Path(__file__).resolve().parents[1]
GUIDE: Path = LAB_ROOT / "guide"
PAGES: Path = GUIDE / "docs"
OUT: Path = LAB_ROOT / "index.html"
REPO_BLOB: str = "https://github.com/evekhm/all-about-agents/blob/main/ep01_securing_agent_to_database-lab"

# What each diagram step adds; shown under the figure when a step is selected.
DIAGRAM_STEPS: dict[int, tuple[str, str]] = {
    0: ("Projects", "Five empty projects with their APIs turned on: the frames in the picture."),
    1: ("The vulnerable prototype", "The whole left side: an agent built the common way, a database, open internet egress, and an attacker sink."),
    2: ("Governed network and data tier", "The bottom band and the data tier: no way out to the internet, and a database reachable only through a private endpoint."),
    3: ("The tool server", "MCP Toolbox and the governed agent. The model no longer writes SQL or names the user."),
    4: ("Let the database decide", "Row security and stored-procedure writes inside Cloud SQL."),
    5: ("Prove who is calling", "Keycloak and tokenx: the user's token is swapped for a short-lived one locked to one tool server."),
    6: ("Gates in and out", "Ingress and egress Envoy, plus CSP and image stripping in the browser."),
    7: ("Screen what goes in and comes back", "Model Armor and Sensitive Data Protection, called inline and failing closed."),
    8: ("A human approves every write", "The ADK 2.x workflow with a quarantine LLM and an approval pause."),
    9: ("See every call, stop any agent", "The VPC Service Controls perimeter, the 400-day audit sink and the kill switch."),
}

MD_EXTENSIONS: list[str] = [
    "admonition", "attr_list", "def_list", "md_in_html", "tables", "toc",
    "pymdownx.details", "pymdownx.highlight", "pymdownx.inlinehilite", "pymdownx.superfences", "pymdownx.tasklist",
]
MD_CONFIG: dict[str, dict[str, Any]] = {"pymdownx.highlight": {"use_pygments": False}}


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def read_nav() -> list[tuple[str, list[tuple[str, str]]]]:
    """Returns [(group title, [(page title, file)])] from zensical.toml; a single page is its own group."""
    config: dict[str, Any] = tomllib.loads((GUIDE / "zensical.toml").read_text(encoding="utf-8"))
    groups: list[tuple[str, list[tuple[str, str]]]] = []
    for entry in config["project"]["nav"]:
        ((title, value),) = entry.items()
        if isinstance(value, str):
            groups.append((title, [(title, value)]))
        else:
            groups.append((title, [next(iter(item.items())) for item in value]))
    return groups


def split_front_matter(text: str) -> tuple[dict[str, str], str]:
    match = re.match(r"^---\n(.*?)\n---\n", text, flags=re.S)
    if not match:
        return {}, text
    meta: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip()
    return meta, text[match.end():]


# guide page file -> its position on the single page; set by build() before any page is rendered
PAGE_INDEX: dict[str, int] = {}


def _rewrite_page_links(rendered: str) -> str:
    """Turn links between guide pages (other.md, other.md#part) into anchors on this single page."""

    def target(match: re.Match[str]) -> str:
        name, frag = match.group(1), match.group(2)
        if name not in PAGE_INDEX:
            return match.group(0)
        if frag:
            return f'href="#p{PAGE_INDEX[name]}-{frag}"'
        return f'href="#{Path(name).stem}"'

    return re.sub(r'href="([a-z0-9-]+\.md)(?:#([^"]+))?"', target, rendered)


def render_page(file: str, index: int) -> tuple[dict[str, str], str, str]:
    """Returns (front matter, page title, body HTML) for one guide page."""
    meta, body = split_front_matter((PAGES / file).read_text(encoding="utf-8"))
    title_match = re.search(r"^# (.+)$", body, flags=re.M)
    title: str = title_match.group(1).strip() if title_match else file
    body = body[title_match.end():] if title_match else body
    # the interactive figure replaces the static step image
    body = re.sub(r"^!\[[^\]]*\]\(img/(architecture|step-\d+)\.png\)\s*$", "", body, count=1, flags=re.M)
    converter = markdown.Markdown(extensions=MD_EXTENSIONS, extension_configs=MD_CONFIG)
    rendered: str = converter.convert(body)
    # keep heading ids unique across the single page
    rendered = re.sub(r' id="([^"]+)"', lambda m: f' id="p{index}-{m.group(1)}"', rendered)
    rendered = rendered.replace('href="#', f'href="#p{index}-')
    rendered = _rewrite_page_links(rendered)
    return meta, title, rendered


def section(file: str, index: int) -> str:
    meta, title, body = render_page(file, index)
    key: str = Path(file).stem
    chips: list[str] = []
    status: str = meta.get("lab_status", "")
    if status:
        chips.append(f'<span class="chip st-{esc(status.replace(" ", "-"))}">{esc(status)}</span>')
    if meta.get("time"):
        chips.append(f'<span class="chip">{esc(meta["time"])}</span>')
    if meta.get("flips"):
        chips.append(f'<span class="chip flips">flips: {esc(meta["flips"])}</span>')
    if "diagram" in meta:
        chips.append(f'<button class="see" type="button" data-show="{esc(meta["diagram"])}">Show in the picture</button>')
    chips.append(f'<label class="done"><input type="checkbox" data-check="step-{esc(key)}"> done</label>')
    extra: str = " attacks" if key == "step-1-attacks" else ""
    heading: str = "Overview" if key == "index" else title
    return (f'<section class="step" id="{esc(key)}"><div class="sh"><h2>{esc(heading)}</h2>'
            f'<div class="meta">{"".join(chips)}</div></div><div class="content{extra}">{body}</div></section>')


def stepper(groups: list[tuple[str, list[tuple[str, str]]]]) -> str:
    pills: list[str] = []
    for title, pages in groups:
        first: str = Path(pages[0][1]).stem
        meta, _ = split_front_matter((PAGES / pages[0][1]).read_text(encoding="utf-8"))
        show: str = meta.get("diagram", "-1")
        status: str = meta.get("lab_status", "")
        label: str = title.split(" · ")[0]
        pills.append(f'<a class="pill st-{esc(status.replace(" ", "-"))}" href="#{first}" data-show="{esc(show)}" '
                     f'data-key="{first}"><span class="pn">{esc(label)}</span><span class="ps">{esc(status)}</span></a>')
    return '<nav class="stepper">' + "".join(pills) + "</nav>"


def build() -> str:
    groups = read_nav()
    PAGE_INDEX.clear()
    PAGE_INDEX.update({file: i for i, file in enumerate(f for _, pages in groups for _, f in pages)})
    sections: list[str] = []
    index: int = 0
    for title, pages in groups:
        if len(pages) > 1:
            sections.append(f'<div class="grouphead">{esc(title)}</div>')
        for _, file in pages:
            sections.append(section(file, index))
            index += 1
    steps_js: str = json.dumps({str(k): {"t": v[0], "a": v[1]} for k, v in DIAGRAM_STEPS.items()}).replace("</", "<\\/")
    return (TEMPLATE.replace("{{STEPPER}}", stepper(groups))
            .replace("{{SVG}}", lab_diagram.render_svg())
            .replace("{{SECTIONS}}", "\n".join(sections))
            .replace("{{STEPS_JS}}", steps_js)
            .replace("{{REPO}}", REPO_BLOB))


TEMPLATE: str = r"""<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Episode 01 lab · Break it, then fix it</title>
<style>
  :root {
    --bg: #f6f8fb; --panel: #ffffff; --ink: #0f172a; --muted: #475569; --dim: #64748b; --line: #cbd5e1;
    --cyan: #0369a1; --cyan-soft: rgba(3,105,161,.09); --good: #15803d; --good-soft: rgba(21,128,61,.09);
    --warn: #c2410c; --warn-soft: rgba(194,65,12,.10); --stop: #b91c1c; --stop-soft: rgba(185,28,28,.08);
    --amber: #b45309; --amber-soft: rgba(180,83,9,.10); --shadow: 0 4px 20px rgba(15,23,42,.06);
    --sans: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    --mono: "JetBrains Mono", "SFMono-Regular", Consolas, monospace;
  }
  html[data-theme="dark"] {
    --bg: #09131c; --panel: #0e1c2a; --ink: #ecf3fb; --muted: #b5c9de; --dim: #7f9ab5; --line: #21405c;
    --cyan: #5fd4ff; --cyan-soft: rgba(95,212,255,.13); --good: #52e29a; --good-soft: rgba(82,226,154,.13);
    --warn: #ff9a52; --warn-soft: rgba(255,154,82,.14); --stop: #ff6b7c; --stop-soft: rgba(255,107,124,.14);
    --amber: #ffbe55; --amber-soft: rgba(255,190,85,.14); --shadow: 0 12px 32px rgba(0,0,0,.35);
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--ink); font-family: var(--sans); font-size: 16px; line-height: 1.6; -webkit-font-smoothing: antialiased; }
  a { color: var(--cyan); }
  code { font-family: var(--mono); font-size: .86em; background: var(--cyan-soft); padding: 1px 5px; border-radius: 4px; }
  .wrap { max-width: 1120px; margin: 0 auto; padding: 0 20px 80px; }
  header.hero { padding: 36px 0 12px; }
  .kicker { font-family: var(--mono); font-size: 12px; font-weight: 700; letter-spacing: .08em; color: var(--cyan); text-transform: uppercase; }
  h1 { font-size: 38px; line-height: 1.15; margin: 8px 0 10px; letter-spacing: -.02em; }
  .lede { font-size: 18px; color: var(--muted); max-width: 820px; margin: 0; }
  .topbar { display: flex; justify-content: space-between; align-items: center; padding-top: 16px; font-size: 14px; }
  .theme { background: var(--panel); color: var(--ink); border: 1px solid var(--line); border-radius: 8px; padding: 5px 10px; cursor: pointer; font: inherit; font-size: 13px; }
  .cards3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin: 24px 0; }
  .card { background: var(--panel); border: 1px solid var(--line); border-radius: 12px; padding: 16px 18px; box-shadow: var(--shadow); }
  .card h3 { margin: 0 0 6px; font-size: 16px; }
  .card p { margin: 0; color: var(--muted); font-size: 14.5px; }
  .first { border-left: 4px solid var(--good); }
  .agent { border-left: 4px solid var(--cyan); }
  .stepper { position: sticky; top: 0; z-index: 5; display: flex; gap: 6px; flex-wrap: wrap; padding: 10px 0; background: var(--bg); border-bottom: 1px solid var(--line); }
  .pill { display: flex; flex-direction: column; align-items: center; min-width: 64px; padding: 5px 8px; border-radius: 9px; border: 1px solid var(--line); background: var(--panel); text-decoration: none; color: var(--ink); }
  .pill .pn { font-weight: 800; font-size: 15px; }
  .pill .ps { font-size: 10.5px; color: var(--dim); white-space: nowrap; }
  .pill.active { outline: 2px solid var(--cyan); }
  .pill.is-done .pn::after { content: " ✓"; color: var(--good); }
  .st-ready .ps, .chip.st-ready { color: var(--good); }
  .st-partly-ready .ps, .chip.st-partly-ready, .st-SQL-ready .ps, .chip.st-SQL-ready { color: var(--amber); }
  .figure { background: var(--panel); border: 1px solid var(--line); border-radius: 14px; padding: 16px; margin: 18px 0 8px; box-shadow: var(--shadow); }
  .figbar { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-bottom: 8px; }
  .figbar button { font: inherit; font-size: 13px; padding: 5px 10px; border-radius: 8px; border: 1px solid var(--line); background: var(--panel); color: var(--ink); cursor: pointer; }
  .figbar .now { font-weight: 700; }
  .figbar .what { color: var(--muted); font-size: 14px; flex-basis: 100%; }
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
  .legend { display: flex; gap: 18px; flex-wrap: wrap; font-size: 13px; color: var(--dim); margin-top: 6px; }
  .legend span::before { content: ""; display: inline-block; width: 12px; height: 12px; border-radius: 3px; margin-right: 6px; vertical-align: -2px; border: 2px solid var(--line); }
  .legend .l-now::before { border-color: var(--cyan); background: var(--cyan-soft); }
  .legend .l-done::before { border-color: var(--good); }
  .legend .l-later::before { opacity: .3; }
  section.step { background: var(--panel); border: 1px solid var(--line); border-radius: 14px; padding: 22px 24px; margin: 22px 0; box-shadow: var(--shadow); scroll-margin-top: 80px; }
  section.step.later { padding: 16px 24px; }
  .sh h2 { margin: 0; font-size: 24px; letter-spacing: -.01em; }
  .meta { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin: 8px 0 4px; }
  .chip { font-size: 12px; font-weight: 600; border: 1px solid var(--line); border-radius: 999px; padding: 2px 10px; color: var(--muted); }
  .chip.flips { color: var(--cyan); border-color: var(--cyan); }
  .see { font: inherit; font-size: 12.5px; border: 1px solid var(--cyan); color: var(--cyan); background: var(--cyan-soft); border-radius: 999px; padding: 2px 10px; cursor: pointer; }
  label.done { font-size: 13px; color: var(--dim); cursor: pointer; margin-left: auto; }
  .story { font-size: 17px; color: var(--ink); border-left: 3px solid var(--cyan); padding: 2px 0 2px 14px; margin: 14px 0; }
  ol.do { padding-left: 22px; }
  ol.do > li { margin: 14px 0; }
  .small { font-size: 14px; color: var(--muted); margin: 6px 0; }
  .code { position: relative; margin: 8px 0; }
  .code pre { margin: 0; background: #0f172a; color: #e2e8f0; border-radius: 10px; padding: 14px 16px; overflow-x: auto; font-family: var(--mono); font-size: 13px; line-height: 1.55; }
  html[data-theme="dark"] .code pre { background: #050c13; border: 1px solid var(--line); }
  .copy { position: absolute; top: 8px; right: 8px; font: inherit; font-size: 12px; padding: 3px 9px; border-radius: 6px; border: 1px solid #334155; background: #1e293b; color: #e2e8f0; cursor: pointer; }
  .box { border-radius: 10px; padding: 12px 16px; margin: 14px 0; font-size: 15px; }
  .box > b { display: block; margin-bottom: 4px; }
  .box p { margin: 4px 0; }
  .box ul { margin: 4px 0; padding-left: 20px; }
  .box.ok { background: var(--good-soft); border: 1px solid var(--good); }
  .box.warn { background: var(--warn-soft); border: 1px solid var(--warn); }
  .box.todo { background: var(--amber-soft); border: 1px solid var(--amber); }
  table.vals { border-collapse: collapse; margin: 10px 0; font-size: 14px; width: 100%; }
  table.vals th, table.vals td { border: 1px solid var(--line); padding: 6px 10px; text-align: left; vertical-align: top; }
  table.vals th { background: var(--cyan-soft); }
  .atk-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; margin: 12px 0; }
  .atk { border: 1px solid var(--line); border-left: 4px solid var(--stop); border-radius: 10px; padding: 12px 14px; position: relative; }
  .atk-h { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  .atk .tag { font-family: var(--mono); font-weight: 800; font-size: 12px; color: #fff; background: var(--stop); border-radius: 6px; padding: 1px 7px; }
  .atk .as { font-size: 12.5px; color: var(--dim); }
  .atk p { margin: 6px 0 0; font-size: 14px; }
  .atk .means { color: var(--muted); font-style: italic; }
  .atk label.done { position: absolute; top: 10px; right: 12px; }
  .atk .code pre { font-size: 12.5px; white-space: pre-wrap; }
  dl.gloss { display: grid; grid-template-columns: 220px 1fr; gap: 8px 18px; font-size: 15px; }
  dl.gloss dt { font-weight: 700; }
  dl.gloss dd { margin: 0; color: var(--muted); }
  footer { margin-top: 40px; font-size: 14px; color: var(--dim); }
  .svgwrap { overflow-x: auto; }
  .content h2 { font-size: 19px; margin: 26px 0 8px; }
  .content p, .content li { font-size: 15.5px; }
  .content table { border-collapse: collapse; margin: 10px 0; font-size: 14px; width: 100%; }
  .content th, .content td { border: 1px solid var(--line); padding: 6px 10px; text-align: left; vertical-align: top; }
  .content th { background: var(--cyan-soft); }
  .content pre { position: relative; margin: 10px 0; background: #0f172a; color: #e2e8f0; border-radius: 10px; padding: 14px 16px; overflow-x: auto; font-family: var(--mono); font-size: 13px; line-height: 1.55; }
  .content pre code { background: none; padding: 0; color: inherit; font-size: inherit; }
  html[data-theme="dark"] .content pre { background: #050c13; border: 1px solid var(--line); }
  .content .admonition { border-radius: 10px; padding: 10px 16px; margin: 14px 0; border: 1px solid var(--line); }
  .content .admonition-title { font-weight: 700; margin: 0 0 4px; }
  .content .admonition.warning { background: var(--warn-soft); border-color: var(--warn); }
  .content .admonition.tip { background: var(--good-soft); border-color: var(--good); }
  .content .admonition.note { background: var(--amber-soft); border-color: var(--amber); }
  .content dl dt { font-weight: 700; margin-top: 10px; }
  .content dl dd { margin: 2px 0 0 0; color: var(--muted); }
  .content img { max-width: 100%; }
  .atk-check { font-size: 13px; font-weight: 400; color: var(--dim); margin-left: 10px; }
  .grouphead { font-family: var(--mono); font-size: 12px; font-weight: 700; letter-spacing: .08em; color: var(--cyan); text-transform: uppercase; margin: 36px 0 -8px; }

  @media (max-width: 760px) {
    .stepper { flex-wrap: nowrap; overflow-x: auto; }
    .pill { flex: 0 0 auto; }
    #arch { min-width: 900px; }
    .cards3, .atk-grid { grid-template-columns: 1fr; }
    dl.gloss { grid-template-columns: 1fr; }
    h1 { font-size: 30px; }
  }
  .content img { max-width: 100%; height: auto; border-radius: 6px; cursor: zoom-in; transition: box-shadow 0.15s ease; }
  .content img:hover { box-shadow: 0 4px 18px rgba(15, 23, 42, 0.18); }
  #lab-lightbox { position: fixed; inset: 0; z-index: 9999; display: none; flex-direction: column; align-items: center; justify-content: center; gap: 10px; padding: 20px; background: rgba(9, 19, 28, 0.88); backdrop-filter: blur(3px); }
  #lab-lightbox.is-open { display: flex; }
  #lab-lightbox .lb-bar { width: min(96vw, 1500px); display: flex; align-items: center; justify-content: space-between; gap: 12px; color: #e2e8f0; font-size: 13px; }
  #lab-lightbox .lb-actions { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
  #lab-lightbox .lb-open { color: #7dd3fc; text-decoration: none; font-weight: 600; }
  #lab-lightbox .lb-close { background: rgba(255,255,255,0.14); color: #fff; border: 1px solid rgba(255,255,255,0.25); border-radius: 6px; padding: 4px 10px; font-size: 14px; cursor: pointer; }
  #lab-lightbox img { max-width: 96vw; max-height: 86vh; width: auto; height: auto; object-fit: contain; background: #fff; border-radius: 8px; box-shadow: 0 12px 40px rgba(0,0,0,0.55); cursor: zoom-out; }
</style>
</head>
<body>
<div class="wrap">
<div class="topbar"><span><a href="../index.html">← All About Agents Home</a> · <a href="../ep01_securing_agent_to_database.html">Episode 01</a></span><button class="theme" id="theme" type="button">◑ Dark mode</button></div>
<header class="hero">
  <div class="kicker">All About Agents · Episode 01 · Hands-on lab</div>
  <h1>Break it, then fix it</h1>
  <p class="lede">You build the agent from Episode 01 the way first versions usually get built, watch eight attacks succeed against it, and then add one control at a time until each attack is blocked. Every step changes one thing you can see.</p>
</header>

{{STEPPER}}

<div class="figure">
  <div class="figbar">
    <button type="button" id="prev">◀</button><span class="now" id="now">The whole lab</span><button type="button" id="next">▶</button>
    <button type="button" id="all">Show everything</button>
    <span class="what" id="what">Left: the vulnerable prototype (step 1). Right: the governed build (steps 2–9). Pick a step to see what it adds.</span>
  </div>
  <div class="svgwrap">{{SVG}}</div>
  <div class="legend"><span class="l-now">added in this step</span><span class="l-done">already built</span><span class="l-later">later steps (faded)</span><span>Blue numbers: the step that adds each box</span></div>
</div>

{{SECTIONS}}


<footer>
  Same guide as a docs site: <a href="guide/site/">guide/site</a> · source pages: <a href="{{REPO}}/guide/docs">guide/docs</a> ·
  <a href="{{REPO}}/PROGRESS.md">PROGRESS.md</a> (what's built and verified) ·
  <a href="{{REPO}}/docs/AGENT_RUNBOOK.md">AGENT_RUNBOOK.md</a> (for a coding agent) ·
  <a href="../ep01_securing_agent_to_database.html">Episode 01</a>.
  Synthetic data only. Tear the lab down when you're not using it (see Clean up).
</footer>
</div>

<script>
(function () {
  var STEPS = {{STEPS_JS}};
  var order = Object.keys(STEPS).map(Number).sort(function (a, b) { return a - b; });
  var nodes = document.querySelectorAll("#arch .node");
  var current = null;

  function show(n) {
    current = n;
    nodes.forEach(function (el) {
      var s = Number(el.getAttribute("data-step"));
      el.classList.remove("future", "current");
      if (n === null) return;
      if (s > n) el.classList.add("future");
      else if (s === n) el.classList.add("current");
    });
    var now = document.getElementById("now"), what = document.getElementById("what");
    if (n === null) {
      now.textContent = "The whole lab";
      what.textContent = "Left: the vulnerable prototype (step 1). Right: the governed build (steps 2–9). Pick a step to see what it adds.";
    } else {
      now.textContent = "Step " + n + " · " + STEPS[n].t;
      what.textContent = STEPS[n].a;
    }
    document.querySelectorAll(".pill").forEach(function (p) {
      p.classList.toggle("active", n !== null && Number(p.getAttribute("data-show")) === n);
    });
  }

  document.getElementById("all").addEventListener("click", function () { show(null); });
  document.getElementById("next").addEventListener("click", function () {
    var i = current === null ? -1 : order.indexOf(current);
    show(order[Math.min(i + 1, order.length - 1)]);
  });
  document.getElementById("prev").addEventListener("click", function () {
    var i = current === null ? order.length : order.indexOf(current);
    show(order[Math.max(i - 1, 0)]);
  });
  document.querySelectorAll(".see").forEach(function (b) {
    b.addEventListener("click", function () {
      var n = Number(b.getAttribute("data-show"));
      show(n < 0 ? null : n);
      document.querySelector(".figure").scrollIntoView({ behavior: "smooth", block: "start" });
    });
  });
  document.querySelectorAll(".pill").forEach(function (p) {
    p.addEventListener("click", function () {
      var n = Number(p.getAttribute("data-show"));
      show(n < 0 ? null : n);
    });
  });

  // copy buttons on every code block
  document.querySelectorAll(".content pre").forEach(function (pre) {
    var b = document.createElement("button"); b.type = "button"; b.className = "copy"; b.textContent = "Copy";
    pre.appendChild(b);
  });
  // a "tried" checkbox on every attack heading (T1-T8)
  document.querySelectorAll(".content.attacks h2").forEach(function (h) {
    var id = "atk-" + (h.id || h.textContent.trim().slice(0, 24));
    var l = document.createElement("label"); l.className = "atk-check";
    l.innerHTML = '<input type="checkbox" data-check="' + id + '"> tried';
    h.appendChild(l);
  });
  document.querySelectorAll(".copy").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var pre = btn.closest("pre"); var code = pre.querySelector("code");
      var text = (code || pre).innerText;
      var done = function () { btn.textContent = "Copied"; setTimeout(function () { btn.textContent = "Copy"; }, 1400); };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done, function () { fallback(text); done(); });
      } else { fallback(text); done(); }
    });
  });
  function fallback(text) {
    var ta = document.createElement("textarea"); ta.value = text; document.body.appendChild(ta);
    ta.select(); try { document.execCommand("copy"); } catch (e) {} document.body.removeChild(ta);
  }

  // progress checkboxes, remembered in this browser only
  var KEY = "ep01-lab-progress";
  var saved = {};
  try { saved = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { saved = {}; }
  function markPills() {
    document.querySelectorAll(".pill").forEach(function (p) {
      p.classList.toggle("is-done", !!saved["step-" + p.getAttribute("data-key")]);
    });
  }
  document.querySelectorAll("input[data-check]").forEach(function (cb) {
    var k = cb.getAttribute("data-check");
    cb.checked = !!saved[k];
    cb.addEventListener("change", function () {
      saved[k] = cb.checked;
      try { localStorage.setItem(KEY, JSON.stringify(saved)); } catch (e) {}
      markPills();
    });
  });
  markPills();

  // theme
  var themeBtn = document.getElementById("theme");
  function setTheme(t) {
    document.documentElement.setAttribute("data-theme", t);
    themeBtn.textContent = t === "dark" ? "◑ Light mode" : "◑ Dark mode";
    try { localStorage.setItem("theme", t); } catch (e) {}
  }
  try { var t0 = localStorage.getItem("theme"); if (t0) setTheme(t0); } catch (e) {}
  themeBtn.addEventListener("click", function () {
    setTheme(document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark");
  });

  // click-to-zoom lightbox on any diagram image
  function ensureLightbox() {
    var el = document.getElementById("lab-lightbox");
    if (el) return el;
    el = document.createElement("div");
    el.id = "lab-lightbox";
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-modal", "true");
    el.innerHTML =
      '<div class="lb-bar"><span class="lb-cap"></span><span class="lb-actions">' +
      '<a class="lb-open" target="_blank" rel="noopener">Open full size ↗</a>' +
      '<button type="button" class="lb-close" aria-label="Close">✕ Close (Esc)</button></span></div><img alt="">';
    el.addEventListener("click", function (e) {
      if (e.target === el || e.target.tagName === "IMG" || e.target.classList.contains("lb-close")) {
        el.classList.remove("is-open");
      }
    });
    document.body.appendChild(el);
    return el;
  }
  document.addEventListener("click", function (e) {
    var img = e.target && e.target.closest ? e.target.closest(".content img") : null;
    if (!img || img.closest("#lab-lightbox")) return;
    var overlay = ensureLightbox();
    var src = img.currentSrc || img.src;
    overlay.querySelector("img").src = src;
    overlay.querySelector("img").alt = img.alt || "";
    overlay.querySelector(".lb-cap").textContent = img.alt || "Diagram";
    overlay.querySelector(".lb-open").href = src;
    overlay.classList.add("is-open");
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") {
      var overlay = document.getElementById("lab-lightbox");
      if (overlay) overlay.classList.remove("is-open");
    }
  });

  var m = /^#step-(\d+)$/.exec(location.hash);
  show(m && STEPS[m[1]] ? Number(m[1]) : null);
})();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    OUT.write_text(build(), encoding="utf-8")
    print(f"wrote {OUT}")
