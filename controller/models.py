"""Data shapes and custom errors shared across the controller."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any




# ---- Custom errors: one per failure category, so callers can react precisely ----
class ControllerError(Exception):
    """Base class for every error the controller raises on purpose."""


class InvalidTopicError(ControllerError):
    """The research topic was empty, too long, not a string, or suspicious."""


class MalformedDataError(ControllerError):
    """A module returned data that does not match the agreed contract."""


class ModuleFailureError(ControllerError):
    """A module crashed or kept failing after all retries."""


class NoUsablePapersError(ControllerError):
    """Every paper was malformed or quarantined, so there is nothing to analyze."""


class ConfigurationError(ControllerError):
    """Setup problem (for example a missing API key). Retrying cannot fix it."""


class QuotaExceededError(ControllerError):
    """The AI service's DAILY request quota is used up. Retrying cannot fix it."""


@dataclass(frozen=True)
class Paper:
    """One validated research paper. Frozen = cannot be altered after creation."""

    title: str
    abstract: str
    url: str = ""
    authors: tuple[str, ...] = ()
    published: str = ""
    source: str = ""

    @classmethod
    def from_raw(cls, raw: Any) -> "Paper":
        """Convert untrusted data (expected: a dict) into a validated Paper.

        Raises MalformedDataError if anything is wrong. Never returns half-valid data.
        Extra keys (like paper_id) are ignored. Optional text fields that have
        the wrong type are ignored instead of failing the whole paper.
        """
        if not isinstance(raw, dict):
            raise MalformedDataError(f"Paper must be a dict, got {type(raw).__name__}")

        title = raw.get("title")
        abstract = raw.get("abstract")
        if not isinstance(title, str) or not title.strip():
            raise MalformedDataError("Paper 'title' must be a non-empty string")
        if not isinstance(abstract, str) or not abstract.strip():
            raise MalformedDataError("Paper 'abstract' must be a non-empty string")

        url = raw.get("url", "")
        if not isinstance(url, str):
            raise MalformedDataError("Paper 'url' must be a string")

        authors = raw.get("authors", [])
        if not isinstance(authors, list) or not all(isinstance(a, str) for a in authors):
            raise MalformedDataError("Paper 'authors' must be a list of strings")

        published = raw.get("published")
        source = raw.get("source")
        return cls(
            title.strip(), abstract.strip(), url.strip(), tuple(authors),
            published.strip() if isinstance(published, str) else "",
            source.strip() if isinstance(source, str) else "",
        )


@dataclass(frozen=True)
class ResearchReport:
    """The final result the controller hands back to the caller."""

    topic: str
    summary: str
    comparison: str
    gaps: tuple[str, ...]
    conclusion: str
    papers_used: tuple[Paper, ...]
    papers_dropped: int
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        """Convert the report to plain dicts/lists (for JSON, UI, or storage)."""
        return asdict(self)

    def to_json(self) -> str:
        """Serialize the report as pretty JSON text."""
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False)