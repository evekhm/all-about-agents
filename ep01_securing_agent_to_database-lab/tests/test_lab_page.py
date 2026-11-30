"""The lab walkthrough page (index.html) is generated; it must match its generator and the guide's commands."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

LAB_ROOT: Path = Path(__file__).resolve().parents[1]


def _builder() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_lab_page", LAB_ROOT / "docs" / "build_lab_page.py")
    assert spec is not None and spec.loader is not None
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_index_html_is_up_to_date() -> None:
    built: str = _builder().build()
    on_disk: str = (LAB_ROOT / "index.html").read_text(encoding="utf-8")
    assert built == on_disk, "index.html is stale: run .venv/bin/python docs/build_lab_page.py"


def test_page_and_guide_share_the_deploy_commands() -> None:
    page: str = (LAB_ROOT / "index.html").read_text(encoding="utf-8")
    guide: str = (LAB_ROOT / "docs" / "LAB_GUIDE.md").read_text(encoding="utf-8")
    for fragment in (
        "--network naive-vpc --subnet naive-subnet --vpc-egress all-traffic",
        "--config services/naive_app/cloudbuild.yaml",
        "gcloud run deploy attacker-sink --source services/attacker_sink",
        'lab_users = [&quot;user:$LAB_USER&quot;]',
    ):
        plain: str = fragment.replace("&quot;", '"')
        assert fragment in page or plain in page, fragment
        assert plain in guide, plain
