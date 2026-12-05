"""The lab guide has one source (guide/docs/*.md) and two outputs: the Zensical docs site (guide/site/)
and the single page (index.html). These checks keep the source valid and both outputs in step with it."""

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


def test_every_page_is_in_the_nav_and_has_front_matter_and_a_title() -> None:
    nav: list[str] = _nav_files()
    on_disk: list[str] = sorted(p.name for p in PAGES.glob("*.md"))
    assert sorted(nav) == on_disk, "every page in guide/docs must be in the nav, and the reverse"
    for name in nav:
        text: str = (PAGES / name).read_text(encoding="utf-8")
        assert text.startswith("---\n") and "\n---\n" in text, f"{name}: needs front matter"
        assert re.search(r"^# .+", text, flags=re.M), f"{name}: needs a '# Title'"
        assert "status:" not in text.split("\n---\n", 1)[0].replace("lab_status:", ""), \
            f"{name}: use lab_status, not status (Zensical treats status as a page badge)"


def test_images_exist_and_admonitions_use_the_shared_syntax() -> None:
    for page in PAGES.glob("*.md"):
        text: str = page.read_text(encoding="utf-8")
        for src in re.findall(r"!\[[^\]]*\]\((img/[^)]+)\)", text):
            assert (PAGES / src).is_file(), f"{page.name}: missing {src}"
        assert "<aside" not in text, f"{page.name}: use '!!! warning \"Title\"' admonitions"


def test_commands_match_the_deployed_code() -> None:
    text: str = "\n".join(p.read_text(encoding="utf-8") for p in PAGES.glob("*.md"))
    for fragment in (
        "--network naive-vpc --subnet naive-subnet --vpc-egress all-traffic",
        "--config services/naive_app/cloudbuild.yaml",
        "gcloud run deploy attacker-sink --source services/attacker_sink",
        'lab_users = ["user:$LAB_USER"]',
        "cd infra/terraform/00_projects",
        "cd infra/terraform/01_naive_prototype",
        "cd infra/terraform/02_governed_foundation",
        "cd ../03_tool_server",
        "services/mcp_toolbox/service.read.yaml.tmpl",
        "SQL_FILES=03_rls_and_procs.sql,VERIFY_STEP4=true",
        "cd infra/terraform/05_identity_exchange",
        "services/keycloak/cloudbuild.yaml",
        "services/mcp_toolbox/service.read.step5.yaml.tmpl",
        "services/governed_app/service.step6.yaml.tmpl",
        "services/governed_app/cloudbuild.egress.yaml",
        "services/governed_app/cloudbuild.tokenx.yaml",
        "cd infra/terraform/07_screening",
        "services/governed_app/service.step7.yaml.tmpl",
        "services/governed_app/service.step8.yaml.tmpl",
        "services/governed_app/service.step9.yaml.tmpl",
        "POST /approve",
        "cd infra/terraform/09_audit_and_perimeter",
        "./scripts/kill_switch.sh apply",
        "./scripts/cleanup.sh --confirm",
    ):
        assert fragment in text, fragment
    for path in ("services/naive_app/cloudbuild.yaml", "services/attacker_sink/Dockerfile", ".env.example",
                 "infra/terraform/00_projects", "infra/terraform/01_naive_prototype",
                 "infra/terraform/02_governed_foundation", "infra/terraform/03_tool_server",
                 "infra/terraform/05_identity_exchange", "infra/terraform/07_screening",
                 "infra/terraform/09_audit_and_perimeter", "scripts/kill_switch.sh",
                 "scripts/env.sh", "scripts/cleanup.sh", "scripts/verify_step.sh",
                 "services/vpc_verify/run_verify.py", "services/vpc_verify/cloudbuild.yaml",
                 "services/keycloak/cloudbuild.yaml",
                 "services/mcp_toolbox/service.read.yaml.tmpl", "services/mcp_toolbox/service.read.step5.yaml.tmpl",
                 "services/governed_app/cloudbuild.yaml", "services/governed_app/cloudbuild.egress.yaml",
                 "services/governed_app/cloudbuild.tokenx.yaml", "services/governed_app/Dockerfile.tokenx",
                 "services/governed_app/service.step6.yaml.tmpl", "services/governed_app/service.step7.yaml.tmpl",
                 "services/governed_app/service.step8.yaml.tmpl", "services/governed_app/service.step9.yaml.tmpl"):
        assert (LAB_ROOT / path).exists(), path


def test_single_page_is_up_to_date() -> None:
    assert _builder().build() == (LAB_ROOT / "index.html").read_text(encoding="utf-8"), \
        "index.html is stale: run `make guide`"


def test_docs_site_has_a_page_per_nav_entry() -> None:
    site: Path = GUIDE / "site"
    # guide/site/ is build output and not committed; CI builds it before running tests.
    if not site.is_dir() and not os.environ.get("CI"):
        pytest.skip("guide/site not built locally: run `make guide`")
    for name in _nav_files():
        built: Path = site / "index.html" if name == "index.md" else site / Path(name).stem / "index.html"
        assert built.is_file(), f"guide/site is stale or missing {built}: run `make guide`"
        title: str = re.search(r"^# (.+)$", (PAGES / name).read_text(encoding="utf-8"), flags=re.M).group(1)
        first_words: str = " ".join(title.split()[:3])
        assert first_words in built.read_text(encoding="utf-8").replace("&#39;", "'"), \
            f"{built} doesn't contain its page title: run `make guide`"
