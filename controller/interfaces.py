"""Contracts that teammates' modules must satisfy.

The controller imports ONLY this file, never their code. That is what keeps
modules independent: anyone can swap in a new finder as long as it matches.
"""
from __future__ import annotations

from typing import Any, Protocol

from controller.models import Paper


class ResearchFinder(Protocol):
    """Anything with a find_papers(topic) method qualifies."""

    def find_papers(self, topic: str) -> list[dict[str, Any]]:
        """Return a list of raw paper dicts for the topic. Raise on failure."""
        ...


class ResearchAnalyst(Protocol):
    """Anything with an analyze(topic, papers) method qualifies."""

    def analyze(self, topic: str, papers: list[Paper]) -> dict[str, Any]:
        """Return {"summary": str, "comparison": str, "gaps": list[str], "conclusion": str}."""
        ...
