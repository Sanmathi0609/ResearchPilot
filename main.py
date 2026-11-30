"""Command-line entry point (no dashboard needed).

    python main.py "your topic" --demo          fake modules, no network, no API key
    python main.py "your topic" --max-papers 5  REAL arXiv + Gemini (needs GEMINI_API_KEY in .env)
"""
from __future__ import annotations

import argparse
import logging
import sys

from controller.agent_controller import AgentController
from controller.interfaces import ResearchAnalyst, ResearchFinder
from controller.models import ControllerError


def build_modules(demo: bool, max_papers: int) -> tuple[ResearchFinder, ResearchAnalyst]:
    """Create the finder and analyst. --demo uses clearly-labelled FAKE stubs."""
    if demo:
        from tests.fakes import DEMO_RAW_PAPERS, StubAnalyst, StubFinder
        return StubFinder(result=DEMO_RAW_PAPERS), StubAnalyst()
    from adapters import AnalystAdapter, FinderAdapter
    return FinderAdapter(max_results=max_papers), AnalystAdapter()


def main() -> int:
    """Parse arguments, run the controller, print the report, save the log."""
    parser = argparse.ArgumentParser(description="ResearchPilot agent controller")
    parser.add_argument("topic", help="research topic, in quotes")
    parser.add_argument("--demo", action="store_true", help="use fake stub modules")
    parser.add_argument("--max-papers", type=int, default=5, help="papers to collect")
    parser.add_argument("--log-file", default="run_log.json", help="where to save the log")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    exit_code = 0
    controller = None
    try:
        finder, analyst = build_modules(args.demo, args.max_papers)
        controller = AgentController(finder, analyst, max_papers=args.max_papers,retry_delay=5.0)
        print(controller.run(args.topic).to_json())
    except ControllerError as exc:
        print(f"FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
        exit_code = 1

    if controller is not None:
        with open(args.log_file, "w", encoding="utf-8") as handle:
            handle.write(controller.log.to_json())
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
