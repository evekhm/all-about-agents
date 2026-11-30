"""codelab/codelab.md is the lab guide's single source; claat builds it. These checks encode claat's Markdown rules
(verified against claat's own parser) so a broken codelab fails here, not in the publish workflow."""

from __future__ import annotations

import re
from pathlib import Path

LAB_ROOT: Path = Path(__file__).resolve().parents[1]
CODELAB_DIR: Path = LAB_ROOT / "codelab"
SOURCE: str = (CODELAB_DIR / "codelab.md").read_text(encoding="utf-8")


def test_metadata_is_one_paragraph_with_an_id() -> None:
    head: str = SOURCE.split("\n# ", 1)[0]
    lines: list[str] = head.strip().split("\n")
    assert all(line.strip() for line in lines), "claat reads only the first paragraph: no blank lines in metadata"
    keys: set[str] = {line.split(":", 1)[0].strip().lower() for line in lines}
    assert {"id", "summary", "status", "environments"} <= keys


def test_every_step_has_a_duration_in_minutes() -> None:
    steps: list[str] = re.findall(r"^## (.+)\n(.*)$", SOURCE, flags=re.M)
    assert len(steps) >= 8
    for title, next_line in steps:
        match = re.fullmatch(r"Duration: (\d+):(\d\d)", next_line.strip())
        assert match, f"step {title!r} needs 'Duration: mm:ss' on the line after its title"
        assert int(match.group(1)) >= 1, f"step {title!r}: claat reads 'Duration: 0:05' as 5 seconds"


def test_info_boxes_use_aside_html() -> None:
    assert not re.search(r"^(Positive|Negative)\n:", SOURCE, flags=re.M), "use <aside class=...>, not 'Positive / :'"
    assert len(re.findall(r'<aside class="(positive|negative)">', SOURCE)) >= 5


def test_images_exist_and_alt_text_has_no_urls() -> None:
    images: list[tuple[str, str]] = re.findall(r"!\[([^\]]*)\]\((img/[^)]+)\)", SOURCE)
    assert images
    for alt, src in images:
        assert (CODELAB_DIR / src).is_file(), src
        assert "https://" not in alt, "claat turns an image with a URL in its alt text into an iframe"


def test_commands_match_the_deployed_code() -> None:
    for fragment in (
        "--network naive-vpc --subnet naive-subnet --vpc-egress all-traffic",
        "--config services/naive_app/cloudbuild.yaml",
        "gcloud run deploy attacker-sink --source services/attacker_sink",
        'lab_users = ["user:$LAB_USER"]',
        "cd infra/terraform/00_projects",
        "cd infra/terraform/01_naive_prototype",
        "cd infra/terraform/02_governed_foundation",
    ):
        assert fragment in SOURCE, fragment
    for module in ("00_projects", "01_naive_prototype", "02_governed_foundation"):
        assert (LAB_ROOT / "infra" / "terraform" / module).is_dir(), module
    for path in ("services/naive_app/cloudbuild.yaml", "services/attacker_sink/Dockerfile", ".env.example"):
        assert (LAB_ROOT / path).is_file(), path
