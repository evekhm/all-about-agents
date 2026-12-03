"""Verify guide docs, Zensical config, and single-page checklist HTML."""

from __future__ import annotations

from pathlib import Path

LAB_ROOT = Path(__file__).resolve().parents[1]
GUIDE_DOCS = LAB_ROOT / "guide" / "docs"

EXPECTED_PAGES = [
    "index.md",
    "step-0.md",
    "step-1-break.md",
    "step-2-compiled-rag.md",
    "step-3-trust-layers.md",
    "step-4-acl-caching.md",
    "step-5-tiering.md",
    "step-6-evals-pinning.md",
]


def test_all_guide_pages_exist_and_are_non_empty() -> None:
    for fname in EXPECTED_PAGES:
        p = GUIDE_DOCS / fname
        assert p.is_file(), f"Missing guide page: {p}"
        assert len(p.read_text(encoding="utf-8").strip()) >= 120


def test_zensical_config_references_every_page() -> None:
    cfg = (LAB_ROOT / "guide" / "zensical.toml").read_text(encoding="utf-8")
    for fname in EXPECTED_PAGES:
        assert fname in cfg, f"{fname} missing from zensical.toml"


def test_built_single_page_checklist_exists_after_guide_build() -> None:
    index_html = LAB_ROOT / "index.html"
    assert index_html.is_file(), "Run `make guide` to build index.html"
    text = index_html.read_text(encoding="utf-8")
    assert "CR-2026-8841" in text
    assert "FORCE ROW LEVEL SECURITY" in text
