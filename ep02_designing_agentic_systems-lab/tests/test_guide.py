"""Keeps guide/docs/*.md, guide/zensical.toml, guide/site/, and single-page index.html in sync."""

from __future__ import annotations

import importlib.util
import os
import re
import tomllib
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

LAB_ROOT: Path = Path(__file__).resolve().parents[1]
GUIDE: Path = LAB_ROOT / "guide"
PAGES: Path = GUIDE / "docs"


def _nav_files() -> list[str]:
    config: dict[str, Any] = tomllib.loads((GUIDE / "zensical.toml").read_text(encoding="utf-8"))
    files: list[str] = []
    for entry in config["project"]["nav"]:
        ((_, value),) = entry.items()
        files.extend([value] if isinstance(value, str) else [next(iter(item.values())) for item in value])
    return files


def _builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_lab_page", LAB_ROOT / "docs" / "build_lab_page.py")
    assert spec is not None and spec.loader is not None
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_page_is_in_the_nav_and_has_front_matter_and_title() -> None:
    nav: list[str] = _nav_files()
    on_disk: list[str] = sorted(p.name for p in PAGES.glob("*.md"))
    assert sorted(nav) == on_disk
    for name in nav:
        text: str = (PAGES / name).read_text(encoding="utf-8")
        assert text.startswith("---\n") and "\n---\n" in text, f"{name}: missing front matter"
        assert re.search(r"^# .+", text, flags=re.M), f"{name}: missing '# Title'"


def test_single_page_is_up_to_date() -> None:
    assert _builder().build() == (LAB_ROOT / "index.html").read_text(encoding="utf-8"), \
        "index.html is stale: run `make guide`"


def test_docs_site_has_a_page_per_nav_entry() -> None:
    site: Path = GUIDE / "site"
    if not site.is_dir() and not os.environ.get("CI"):
        pytest.skip("guide/site not built locally: run `make guide`")
    for name in _nav_files():
        built: Path = site / "index.html" if name == "index.md" else site / Path(name).stem / "index.html"
        assert built.is_file(), f"Missing {built}: run `make guide`"
