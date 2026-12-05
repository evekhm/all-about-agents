"""In-VPC verification Cloud Run job runner (used by scripts/verify_step.sh)."""

from __future__ import annotations

import base64
import os
import sys


def decode_script(encoded: str) -> str:
    """Decodes a base64-encoded verification script, raising ValueError if empty."""
    cleaned: str = encoded.strip()
    if not cleaned:
        raise ValueError("SCRIPT_B64 is empty; pass a base64-encoded Python verification snippet.")
    return base64.b64decode(cleaned).decode("utf-8")


def main() -> int:
    source: str = decode_script(os.environ.get("SCRIPT_B64", ""))
    exec(compile(source, "<verify_step>", "exec"), {"__name__": "__main__"})  # noqa: S102
    return 0


if __name__ == "__main__":
    sys.exit(main())
