"""Adapters: connect your teammates' real modules to the controller's interfaces.

Why adapters exist: the controller only knows the Protocols in controller/interfaces.py.
Each adapter translates between that contract and a teammate's real code, so
nobody has to rewrite their module when the contract shifts.
"""
from __future__ import annotations

import os
import re
from types import ModuleType
from typing import Any, Callable, Optional

from controller.models import ConfigurationError, Paper, QuotaExceededError


def _is_daily_quota_error(exc: Exception) -> bool:
    """True for Gemini's 'requests per DAY exceeded' error (retrying within minutes is pointless).

    Per-MINUTE 429s are different: they usually clear within seconds, so they stay retryable.
    """
    text = str(exc)
    return "RESOURCE_EXHAUSTED" in text and "PerDay" in text


def _daily_quota_message(exc: Exception) -> str:
    """Build a short, readable message instead of dumping Google's giant error dict."""
    match = re.search(r"retry in ((?:\d+h)?(?:\d+m)?)", str(exc))
    hint = match.group(1) if match and match.group(1) else ""
    reset = (f"Resets in about {hint} (the daily counter resets at midnight Pacific time). "
             if hint else "The daily counter resets at midnight Pacific time. ")
    return ("Gemini daily request quota is used up. " + reset +
            "Options: wait, set GEMINI_MODEL in .env to another model (each model has its own "
            "daily quota), or enable billing on the Google project.")


class FinderAdapter:
    """Wraps research_finder.py (Member 1) so failures are RAISED, not swallowed.

    Member 1's find_research() returns [] when arXiv is down, which looks exactly
    like "no papers exist". This adapter calls the lower-level functions instead,
    so a network failure becomes a ConnectionError and the controller can retry it.
    """

    def __init__(self, max_results: int = 10, module: Optional[ModuleType] = None) -> None:
        """max_results = papers to request. `module` is injectable for tests."""
        if module is None:
            import research_finder as module  # imported lazily so tests need no network libs
        self._module = module
        self._max_results = max_results

    def find_papers(self, topic: str) -> list[dict[str, Any]]:
        """Fetch from arXiv, parse, de-duplicate. Raises ConnectionError if arXiv failed."""
        xml_data = self._module.search_arxiv(topic, self._max_results)
        if xml_data is None:
            raise ConnectionError("arXiv request failed or timed out")
        papers = self._module.parse_papers(xml_data)
        return self._module.remove_duplicates(papers)


class AnalystAdapter:
    """Wraps research_analyst.analyze_papers (Member 2)."""

    def __init__(self, analyze_fn: Optional[Callable[[str, list[dict[str, Any]]], dict[str, Any]]] = None) -> None:
        """Pass analyze_fn in tests. Otherwise the real analyst is loaded and the API key checked.

        Raises ConfigurationError immediately if GEMINI_API_KEY is missing, so the
        run fails fast instead of calling arXiv first and failing later.
        """
        if analyze_fn is None:
            from dotenv import load_dotenv
            load_dotenv()
            if not os.getenv("GEMINI_API_KEY"):
                raise ConfigurationError("GEMINI_API_KEY is not set. Add it to your .env file.")
            from research_analyst import analyze_papers as analyze_fn
        self._analyze = analyze_fn

    def analyze(self, topic: str, papers: list[Paper]) -> dict[str, Any]:
        """Convert validated Paper objects to plain dicts and call the analyst."""
        paper_dicts = [
            {"title": p.title, "authors": list(p.authors), "published": p.published,
             "abstract": p.abstract, "url": p.url}
            for p in papers
        ]
        try:
            return self._analyze(topic, paper_dicts)
        except Exception as exc:
            if _is_daily_quota_error(exc):
                raise QuotaExceededError(_daily_quota_message(exc)) from exc
            raise  # anything else (503, per-minute 429, bad JSON) stays retryable