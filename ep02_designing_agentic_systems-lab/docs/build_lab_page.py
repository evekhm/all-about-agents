"""Builds ep02_designing_agentic_systems-lab/index.html from guide/docs/*.md and guide/zensical.toml."""

from __future__ import annotations

import html
import re
import tomllib
from pathlib import Path
from typing import Any

import markdown

LAB_ROOT: Path = Path(__file__).resolve().parents[1]
GUIDE: Path = LAB_ROOT / "guide"
PAGES: Path = GUIDE / "docs"
OUT: Path = LAB_ROOT / "index.html"

MD_EXTENSIONS: list[str] = [
    "admonition",
    "attr_list",
    "def_list",
    "md_in_html",
    "tables",
    "toc",
    "pymdownx.details",
    "pymdownx.highlight",
    "pymdownx.inlinehilite",
    "pymdownx.superfences",
    "pymdownx.tasklist",
]
MD_CONFIG: dict[str, dict[str, Any]] = {"pymdownx.highlight": {"use_pygments": False}}


def _read_nav() -> list[tuple[str, str]]:
    config: dict[str, Any] = tomllib.loads((GUIDE / "zensical.toml").read_text(encoding="utf-8"))
    pages: list[tuple[str, str]] = []
    for entry in config["project"]["nav"]:
        ((title, value),) = entry.items()
        if isinstance(value, str):
            pages.append((title, value))
        else:
            for item in value:
                ((sub_title, sub_file),) = item.items()
                pages.append((sub_title, sub_file))
    return pages


def _split_front_matter(text: str) -> tuple[dict[str, str], str]:
    match = re.match(r"^---\n(.*?)\n---\n", text, flags=re.S)
    if not match:
        return {}, text
    meta: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta, text[match.end():]


def build() -> str:
    nav_pages = _read_nav()
    toc_items: list[str] = []
    sections: list[str] = []

    for idx, (nav_title, filename) in enumerate(nav_pages):
        raw = (PAGES / filename).read_text(encoding="utf-8")
        meta, body = _split_front_matter(raw)
        title_match = re.search(r"^# (.+)$", body, flags=re.M)
        title = title_match.group(1).strip() if title_match else nav_title
        body = body[title_match.end():] if title_match else body
        converter = markdown.Markdown(extensions=MD_EXTENSIONS, extension_configs=MD_CONFIG)
        rendered = converter.convert(body)
        sec_id = Path(filename).stem
        time_chip = f'<span class="chip">{html.escape(meta["time"])}</span>' if "time" in meta else ""
        toc_items.append(f'<li><a href="#{sec_id}">{html.escape(nav_title)}</a></li>')
        sections.append(
            f'<section id="{sec_id}" class="step-card">'
            f'<div class="step-head"><h2>{html.escape(title)}</h2>{time_chip}</div>'
            f"{rendered}</section>"
        )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Episode 02 Chaos Lab · Self-Healing Repo</title>
  <style>
    :root {{ --bg: #ffffff; --fg: #1f2937; --muted: #6b7280; --border: #e5e7eb; --accent: #1d4ed8; --code-bg: #f8fafc; }}
    body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; color: var(--fg); background: var(--bg); line-height: 1.6; }}
    .wrap {{ display: grid; grid-template-columns: 260px minmax(0, 1fr); max-width: 1200px; margin: 0 auto; }}
    aside {{ position: sticky; top: 0; height: 100vh; overflow-y: auto; border-right: 1px solid var(--border); padding: 20px; box-sizing: border-box; }}
    aside h1 {{ font-size: 1rem; margin: 0 0 12px; }}
    aside ul {{ list-style: none; padding: 0; margin: 0; }}
    aside li {{ margin: 6px 0; }}
    aside a {{ color: var(--fg); text-decoration: none; font-size: 0.92rem; }}
    aside a:hover {{ color: var(--accent); }}
    main {{ padding: 28px 36px; }}
    .step-card {{ margin-bottom: 40px; padding-bottom: 24px; border-bottom: 1px solid var(--border); }}
    .step-head {{ display: flex; align-items: center; gap: 12px; }}
    .chip {{ font-size: 0.78rem; color: var(--muted); border: 1px solid var(--border); border-radius: 999px; padding: 2px 10px; }}
    pre {{ background: var(--code-bg); border: 1px solid var(--border); border-radius: 8px; padding: 12px 14px; overflow-x: auto; font-size: 0.88rem; }}
    code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.9em; }}
    table {{ border-collapse: collapse; width: 100%; margin: 14px 0; font-size: 0.92rem; }}
    th, td {{ border: 1px solid var(--border); padding: 8px 10px; text-align: left; }}
    th {{ background: var(--code-bg); }}
    .admonition {{ border-left: 4px solid var(--accent); background: #eff6ff; padding: 10px 14px; border-radius: 6px; margin: 14px 0; }}
    .admonition-title {{ font-weight: 600; margin: 0 0 4px; }}
    @media (max-width: 860px) {{ .wrap {{ grid-template-columns: 1fr; }} aside {{ position: static; height: auto; border-right: 0; border-bottom: 1px solid var(--border); }} }}
  </style>
</head>
<body>
  <div class="wrap">
    <aside>
      <h1>Episode 02 · Chaos Lab</h1>
      <p style="font-size:0.84rem;color:var(--muted);margin-top:0;">
        <a href="../ep02_designing_agentic_systems.html">&larr; Back to Episode 02</a><br/>
        <a href="guide/site/">Open Zensical docs site</a>
      </p>
      <ul>{"".join(toc_items)}</ul>
    </aside>
    <main>{"".join(sections)}</main>
  </div>
</body>
</html>
"""


def main() -> None:
    OUT.write_text(build(), encoding="utf-8")
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
