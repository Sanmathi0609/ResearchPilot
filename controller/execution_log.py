"""Execution log: a timestamped record of everything the controller does."""
from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

logger = logging.getLogger("researchpilot")


@dataclass(frozen=True)
class LogEntry:
    """One event in a run."""

    timestamp: str   # ISO-8601 UTC time
    step: str        # e.g. "find_papers"
    status: str      # "started" | "success" | "failure" | "warning"
    message: str


class ExecutionLog:
    """Collects LogEntry objects in memory AND forwards them to Python logging."""

    def __init__(self) -> None:
        self.entries: list[LogEntry] = []

    def record(self, step: str, status: str, message: str) -> None:
        """Append one event and echo it to the standard logger."""
        entry = LogEntry(datetime.now(timezone.utc).isoformat(), step, status, message)
        self.entries.append(entry)
        level = logging.ERROR if status == "failure" else (
            logging.WARNING if status == "warning" else logging.INFO)
        logger.log(level, "[%s] %s: %s", step, status, message)

    def to_json(self) -> str:
        """Serialize the whole log, ready to save to a file or show in a UI."""
        return json.dumps([asdict(e) for e in self.entries], indent=2)
