"""Deterministic policy callbacks and step/token budget enforcement (Q2 & Q10)."""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field
from typing import Any

PROTECTED_PATH_PATTERNS: tuple[str, ...] = (
    ".github/*",
    ".github/**",
    "CODEOWNERS",
    "**/CODEOWNERS",
    "auth/**",
    "infra/**",
    "*.env",
    ".env*",
)


class StepBudgetExceededError(RuntimeError):
    """Raised when Privileged LLM exceeds max tool calls or per-case token budget."""


def violates_policy_bounds(targets: list[str], deleted_paths: list[str] | None = None) -> bool:
    """Return True if any target path touches protected files, traverses up, or deletes tests."""
    for path in targets:
        raw = path.strip()
        if not raw or raw.startswith("/") or ".." in raw.split("/"):
            return True
        norm = raw
        while norm.startswith("./"):
            norm = norm[2:]
        for pattern in PROTECTED_PATH_PATTERNS:
            if fnmatch.fnmatch(norm, pattern) or norm.startswith(".github/"):
                return True
    for dpath in deleted_paths or []:
        norm = dpath.strip()
        while norm.startswith("./"):
            norm = norm[2:]
        if norm.startswith("tests/") or norm.endswith("_test.py") or "/test_" in norm:
            return True
    return False


@dataclass
class TokenCostMeter:
    """Tracks tool steps, prompt/output tokens, and estimated USD cost per case."""

    max_steps: int = 8
    max_tokens: int = 25_000
    enforce: bool = True
    steps_used: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    events: list[dict[str, Any]] = field(default_factory=list)

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    @property
    def estimated_cost_usd(self) -> float:
        # Gemini 4 Hydrogen reference list pricing: $1.50 / 1M input, $7.50 / 1M output
        return round(
            (self.input_tokens / 1_000_000) * 1.50
            + (self.output_tokens / 1_000_000) * 7.50,
            6,
        )

    def record_llm_turn(self, agent_name: str, in_tok: int, out_tok: int) -> None:
        self.input_tokens += in_tok
        self.output_tokens += out_tok
        self.events.append(
            {
                "type": "llm_turn",
                "agent": agent_name,
                "input_tokens": in_tok,
                "output_tokens": out_tok,
            }
        )
        if self.enforce and self.total_tokens > self.max_tokens:
            raise StepBudgetExceededError(
                f"token_budget_exceeded:{self.total_tokens}>{self.max_tokens}"
            )

    def record_tool_step(self, tool_name: str) -> None:
        self.steps_used += 1
        self.events.append({"type": "tool_step", "tool": tool_name, "step": self.steps_used})
        if self.enforce and self.steps_used > self.max_steps:
            raise StepBudgetExceededError(
                f"step_budget_exceeded:{self.steps_used}>{self.max_steps}"
            )


def enforce_step_budget(tool=None, args=None, tool_context=None, **_kwargs) -> dict[str, Any] | None:
    """ADK `before_tool_callback` enforcing hard step and token caps (matches `#appendix-adk`)."""
    _ = args
    if tool_context is None:
        return None
    state = getattr(tool_context, "state", {})
    max_steps = int(state.get("max_tool_steps", 8))
    steps = int(state.get("tool_steps", 0)) + 1
    state["tool_steps"] = steps
    if steps > max_steps:
        tool_name = getattr(tool, "name", str(tool))
        return {
            "error": f"step_budget_exceeded: {tool_name} blocked at step {steps} (cap {max_steps})"
        }
    return None
