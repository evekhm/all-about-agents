"""Renders the lab guide's architecture images: the whole lab, then one image per step with that step highlighted.

Run from the lab root (needs Google Chrome or Chromium):
    .venv/bin/python docs/render_step_images.py
Writes guide/docs/img/architecture.png and step-0.png … step-9.png.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lab_diagram  # noqa: E402

LAB_ROOT: Path = Path(__file__).resolve().parents[1]
OUT_DIR: Path = LAB_ROOT / "guide" / "docs" / "img"
WIDTH: int = 1280
HEIGHT: int = 724
STEPS: list[int | None] = [None, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9]


def find_chrome() -> str:
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        path: str | None = shutil.which(name)
        if path:
            return path
    mac: Path = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    if mac.exists():
        return str(mac)
    raise SystemExit("Google Chrome or Chromium is needed to render the images")


def page(highlight: int | None) -> str:
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'><style>"
        f"{lab_diagram.ARCH_CSS} html, body {{ margin: 0; background: #ffffff; }}"
        f" #arch {{ width: {WIDTH}px; height: {HEIGHT}px; }}"
        f"</style></head><body>{lab_diagram.render_svg(highlight)}</body></html>"
    )


def render(chrome: str, highlight: int | None, target: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        html_path: Path = Path(tmp) / "diagram.html"
        html_path.write_text(page(highlight), encoding="utf-8")
        subprocess.run(
            [chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
             "--force-device-scale-factor=2", f"--window-size={WIDTH},{HEIGHT}",
             f"--screenshot={target}", html_path.as_uri()],
            check=True, capture_output=True,
        )


def shrink(target: Path) -> None:
    """Reduce to a 128-colour palette: the diagram uses few colours, and this keeps each PNG small."""
    try:
        from PIL import Image
    except ImportError:
        return
    image = Image.open(target).convert("RGB")
    image.quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(target, optimize=True)


def main() -> None:
    chrome: str = find_chrome()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for step in STEPS:
        name: str = "architecture.png" if step is None else f"step-{step}.png"
        render(chrome, step, OUT_DIR / name)
        shrink(OUT_DIR / name)
        print(f"wrote guide/docs/img/{name}")


if __name__ == "__main__":
    main()
