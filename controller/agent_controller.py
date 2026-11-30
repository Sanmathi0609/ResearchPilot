"""The Agent Controller: runs the whole ResearchPilot pipeline safely."""
from __future__ import annotations

import time
from typing import Any, Callable

from controller.execution_log import ExecutionLog
from controller.interfaces import ResearchAnalyst, ResearchFinder
from controller.models import (
    ControllerError,
    MalformedDataError,
    NoUsablePapersError,
    Paper,
    ResearchReport,
)
from controller.retry import call_with_retry
from controller.safety import (
    MAX_COMPARISON_LEN,
    MAX_CONCLUSION_LEN,
    MAX_GAP_LEN,
    MAX_SUMMARY_LEN,
    clean_paper,
    clean_text,
    find_injection,
    validate_topic,
)

MAX_GAPS = 20


class AgentController:
    """Orchestrates: topic -> finder -> validation -> analyst -> validation -> report.

    It depends only on the interfaces in interfaces.py, never on teammates' code.
    """

    def __init__(
        self,
        finder: ResearchFinder,
        analyst: ResearchAnalyst,
        *,
        max_papers: int = 10,
        retry_attempts: int = 3,
        retry_delay: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Store the two modules and the tuning settings."""
        self._finder = finder
        self._analyst = analyst
        self._max_papers = max_papers
        self._retry_attempts = retry_attempts
        self._retry_delay = retry_delay
        self._sleep = sleep
        self.log = ExecutionLog()
        self._dropped = 0
        self._warnings: list[str] = []

    # ------------------------------------------------------------------ public
    def run(self, topic: Any) -> ResearchReport:
        """Run the full pipeline and return a ResearchReport.

        Raises a ControllerError subclass on failure (the failure is logged first).
        Read self.log afterwards to see exactly what happened.
        """
        self.log = ExecutionLog()  # fresh log for every run
        self._dropped = 0
        self._warnings = []
        try:
            clean_topic = self._step_validate_topic(topic)
            papers = self._step_find_papers(clean_topic)
            summary, comparison, gaps, conclusion = self._step_analyze(clean_topic, papers)
            report = ResearchReport(
                topic=clean_topic,
                summary=summary,
                comparison=comparison,
                gaps=tuple(gaps),
                conclusion=conclusion,
                papers_used=tuple(papers),
                papers_dropped=self._dropped,
                warnings=tuple(self._warnings),
            )
        except ControllerError as exc:
            self.log.record("run", "failure", f"{type(exc).__name__}: {exc}")
            raise
        self.log.record("run", "success",
                        f"{len(papers)} papers used, {self._dropped} dropped")
        return report

    # ----------------------------------------------------------------- helpers
    def _drop(self, reason: str) -> None:
        """Record that one paper was discarded (counter + warning list + log)."""
        self._dropped += 1
        self._warnings.append(reason)
        self.log.record("validate", "warning", reason)

    def _warn(self, step: str, message: str) -> None:
        """Record a non-fatal problem (warning list + log)."""
        self._warnings.append(message)
        self.log.record(step, "warning", message)

    def _step_validate_topic(self, topic: Any) -> str:
        """Step 1: validate the topic using the safety module."""
        self.log.record("validate_topic", "started", f"raw topic type={type(topic).__name__}")
        clean = validate_topic(topic)
        self.log.record("validate_topic", "success", f"topic={clean!r}")
        return clean

    def _step_find_papers(self, topic: str) -> list[Paper]:
        """Steps 2-3: call the finder (with retries), then validate every paper."""
        self.log.record("find_papers", "started", f"topic={topic!r}")
        raw = call_with_retry(
            self._finder.find_papers, topic,
            attempts=self._retry_attempts, base_delay=self._retry_delay,
            step="find_papers", log=self.log, sleep=self._sleep,
        )
        if not isinstance(raw, list):
            raise MalformedDataError(f"Finder must return a list, got {type(raw).__name__}")
        self.log.record("find_papers", "success", f"received {len(raw)} raw items")

        papers: list[Paper] = []
        for index, item in enumerate(raw):
            if len(papers) >= self._max_papers:
                self.log.record("validate", "warning",
                                f"max_papers={self._max_papers} reached; ignoring the rest")
                break
            try:
                paper = clean_paper(Paper.from_raw(item))
            except MalformedDataError as exc:
                self._drop(f"item #{index} malformed: {exc}")
                continue
            flags = find_injection(f"{paper.title} {paper.abstract}")
            if flags:
                self._drop(f"item #{index} quarantined (possible injection: {flags})")
                continue
            papers.append(paper)

        if not papers:
            raise NoUsablePapersError("No valid papers left after validation")
        self.log.record("validate", "success", f"{len(papers)} papers accepted")
        return papers

    def _step_analyze(self, topic: str, papers: list[Paper]) -> tuple[str, str, list[str], str]:
        """Steps 4-5: call the analyst (with retries), then validate its output."""
        self.log.record("analyze", "started", f"{len(papers)} papers")
        raw = call_with_retry(
            self._analyst.analyze, topic, list(papers),
            attempts=self._retry_attempts, base_delay=self._retry_delay,
            step="analyze", log=self.log, sleep=self._sleep,
        )
        result = self._validate_analysis(raw)
        self.log.record("analyze", "success", f"{len(result[2])} research gaps accepted")
        return result

    def _safe_text(self, label: str, value: Any, max_len: int) -> str:
        """Clean one analysis field. Returns "" (plus a warning) if it looks like an injection.

        None counts as empty. Any other non-string raises MalformedDataError.
        """
        if value is None:
            return ""
        if not isinstance(value, str):
            raise MalformedDataError(f"Analysis '{label}' must be a string")
        text = clean_text(value, max_len)
        flags = find_injection(text)
        if flags:
            self._warn("validate_analysis", f"'{label}' removed (possible injection: {flags})")
            return ""
        return text

    def _validate_analysis(self, raw: Any) -> tuple[str, str, list[str], str]:
        """Check the analyst's output against the contract.

        CONTRACT: {"summary": str, "comparison": str, "gaps": list[str], "conclusion": str}
        (this is exactly what the dashboard in app.py/storage.py displays).
        Only 'summary' is mandatory; the others may be empty.
        """
        if not isinstance(raw, dict):
            raise MalformedDataError(f"Analysis must be a dict, got {type(raw).__name__}")

        summary = self._safe_text("summary", raw.get("summary"), MAX_SUMMARY_LEN)
        if not summary:
            raise MalformedDataError("Analysis 'summary' is missing, empty, or was removed by safety checks")
        comparison = self._safe_text("comparison", raw.get("comparison"), MAX_COMPARISON_LEN)
        conclusion = self._safe_text("conclusion", raw.get("conclusion"), MAX_CONCLUSION_LEN)

        raw_gaps = raw.get("gaps", [])
        if raw_gaps is None:
            raw_gaps = []
        if not isinstance(raw_gaps, list):
            raise MalformedDataError("Analysis 'gaps' must be a list of strings")
        gaps: list[str] = []
        for index, item in enumerate(raw_gaps[:MAX_GAPS]):
            text = self._safe_text(f"gaps[{index}]", item, MAX_GAP_LEN)
            if text:
                gaps.append(text)
        return summary, comparison, gaps, conclusion
