"""agent.py - the Agent Controller's public entry point (Member 4).

The Streamlit dashboard (app.py) does:   from agent import run_research
and expects a dict with: papers, analysis, trace, errors  (see storage.py).
run_research NEVER raises: any failure comes back inside "errors", so the
dashboard shows a message instead of crashing.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from controller.agent_controller import AgentController
from controller.execution_log import ExecutionLog
from controller.interfaces import ResearchAnalyst, ResearchFinder
from controller.models import ControllerError, ResearchReport


def _trace(log: Optional[ExecutionLog]) -> list[dict[str, str]]:
    """Convert the execution log to the dict rows the dashboard's Trace tab shows."""
    if log is None:
        return []
    return [{"time": e.timestamp, "step": e.step, "status": e.status, "detail": e.message}
            for e in log.entries]


def _to_dashboard(report: ResearchReport, trace: list[dict[str, str]]) -> dict[str, Any]:
    """Convert a ResearchReport into the dict shape the dashboard expects."""
    return {
        "papers": [
            {"title": p.title, "authors": list(p.authors), "published": p.published,
             "abstract": p.abstract, "url": p.url, "source": p.source}
            for p in report.papers_used
        ],
        "analysis": {
            "summary": report.summary,
            "comparison": report.comparison,
            "gaps": list(report.gaps),
            "conclusion": report.conclusion,
        },
        "trace": trace,
        "errors": list(report.warnings),  # dropped papers etc.: partial results are fine
    }


def _failure(controller: Optional[AgentController], message: str) -> dict[str, Any]:
    """Build the dashboard result for a run that failed completely."""
    trace = _trace(controller.log if controller else None)
    if not trace:
        trace = [{"time": datetime.now(timezone.utc).isoformat(), "step": "setup",
                  "status": "failure", "detail": message}]
    return {"papers": [], "analysis": {}, "trace": trace, "errors": [message]}


def run_research(
    topic: str,
    max_papers: int = 10,
    *,
    finder: Optional[ResearchFinder] = None,
    analyst: Optional[ResearchAnalyst] = None,
    retry_delay: float = 5.0,
) -> dict[str, Any]:
    """Run the whole pipeline for one topic and return the dashboard's result dict.

    finder / analyst / retry_delay exist for tests; the dashboard calls
    run_research(topic, max_papers) only.
    """
    controller: Optional[AgentController] = None
    try:
        if finder is None or analyst is None:
            from adapters import AnalystAdapter, FinderAdapter  # lazy: errors become results
            analyst = analyst if analyst is not None else AnalystAdapter()
            finder = finder if finder is not None else FinderAdapter(max_results=max_papers)
        controller = AgentController(finder, analyst, max_papers=max_papers,
                                     retry_delay=retry_delay)
        report = controller.run(topic)
    except ControllerError as exc:
        return _failure(controller, f"{type(exc).__name__}: {exc}")
    except Exception as exc:  # unexpected bug or missing package: report, never crash the UI
        if controller is not None:
            controller.log.record("run", "failure", f"unexpected {type(exc).__name__}: {exc}")
        return _failure(controller, f"Unexpected error ({type(exc).__name__}): {exc}")
    return _to_dashboard(report, _trace(controller.log))
