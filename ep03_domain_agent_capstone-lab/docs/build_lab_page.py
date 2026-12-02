"""Generate single-page checklist index.html from guide/docs/*.md using the `markdown` package."""

from __future__ import annotations

from pathlib import Path

import markdown

LAB_ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = LAB_ROOT / "guide" / "docs"
OUT_HTML = LAB_ROOT / "index.html"

ORDER = [
    "index.md",
    "step-0.md",
    "step-1-break.md",
    "step-2-compiled-rag.md",
    "step-3-trust-layers.md",
    "step-4-acl-caching.md",
    "step-5-tiering.md",
    "step-6-evals-pinning.md",
]


def _md_to_html(md_text: str) -> str:
    # Guide docs use ../../../ (Zensical adds one ../ when emitting guide/site/<page>/index.html),
    # whereas single-page index.html sits 1 level under repo root.
    adjusted = md_text.replace("(../../../", "(../")
    return markdown.markdown(adjusted, extensions=["fenced_code", "tables"])


def main() -> None:
    sections: list[str] = []
    for fname in ORDER:
        p = DOCS_DIR / fname
        if p.is_file():
            sections.append(f"<section id='{fname[:-3]}'>{_md_to_html(p.read_text(encoding='utf-8'))}</section>")

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Episode 03 Domain Agent Capstone — Single-Page Checklist</title>
  <style>
    body {{ font-family: Inter, -apple-system, sans-serif; max-width: 860px; margin: 0 auto; padding: 32px 24px; line-height: 1.6; color: #0f172a; background: #f8fafc; }}
    nav {{ margin-bottom: 24px; font-size: 14px; }}
    nav a {{ color: #0369a1; margin-right: 16px; }}
    section {{ background: #fff; border: 1px solid #cbd5e1; border-radius: 12px; padding: 24px 28px; margin-bottom: 20px; }}
    pre {{ background: #0f172a; color: #e2e8f0; padding: 14px 16px; border-radius: 8px; overflow-x: auto; font-size: 13px; }}
    code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.92em; background: #f1f5f9; padding: 1px 5px; border-radius: 4px; }}
    pre code {{ background: transparent; padding: 0; }}
    table {{ border-collapse: collapse; width: 100%; margin: 12px 0; font-size: 14px; }}
    th, td {{ border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; }}
    th {{ background: #f1f5f9; }}
    h1 {{ font-size: 24px; margin-top: 0; }}
    h2 {{ font-size: 18px; color: #0369a1; }}
  </style>
</head>
<body>
  <nav>
    <a href="../index.html">&larr; All About Agents</a>
    <a href="guide/site/">Multi-Page Guide</a>
    <a href="../ep03_q5_domain_specific_agent.html">Read Episode 03 Q5</a>
  </nav>
  {"".join(sections)}
</body>
</html>
"""
    OUT_HTML.write_text(page, encoding="utf-8")
    print(f"Wrote {OUT_HTML}")


if __name__ == "__main__":
    main()
