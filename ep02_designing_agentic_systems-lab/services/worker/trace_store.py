"""Per-case JSONL audit and replay trace store (Episode 02 Q9 & Table 3 / M12)."""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class CaseTrace:
    incident_key: str
    fixture_id: str
    profile: str
    trace_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    started_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    final_state: str = "IN_PROGRESS"
    verdict_reason: str = ""
    attempts: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    pr_url: str | None = None
    fencing_token: int = 0
    steps: list[dict[str, Any]] = field(default_factory=list)

    def add_step(self, node: str, route: str, detail: dict[str, Any] | None = None) -> None:
        self.steps.append(
            {
                "ts": datetime.now(timezone.utc).isoformat(),
                "node": node,
                "route": route,
                "detail": detail or {},
            }
        )


class TraceStore:
    """Append-only JSONL trace store with in-memory query support for tests & replay."""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path
        self._records: list[CaseTrace] = []

    def append(self, trace: CaseTrace) -> None:
        self._records.append(trace)
        if self._path is not None:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(asdict(trace)) + "\n")

    def list_all(self) -> list[CaseTrace]:
        return list(self._records)

    def load_from_disk(self) -> list[dict[str, Any]]:
        if self._path is None or not self._path.exists():
            return []
        return [
            json.loads(line)
            for line in self._path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
