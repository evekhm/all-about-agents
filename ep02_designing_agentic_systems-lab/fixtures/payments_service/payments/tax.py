"""Synthetic payments service module with a deliberate rounding bug for Episode 02 Chaos Lab."""

from __future__ import annotations


def calculate_tax(amount_cents: int, rate: str = "0.0825") -> int:
    """Bug: int() truncates instead of rounding half-up (fails test_tax_rounding)."""
    return int(amount_cents * float(rate))
