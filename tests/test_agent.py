import unittest

import storage  # Member 3's real module (standard library only): proves the dashboard accepts our output
from agent import run_research
from controller.models import ConfigurationError
from tests.fakes import StubAnalyst, StubFinder

GOOD = [
    {"title": "Paper A", "abstract": "Abstract A", "authors": ["X"], "published": "2024-01-02",
     "source": "arXiv", "url": "https://example.com/a"},
    {"title": "Paper B", "abstract": "Abstract B"},
]


class TestRunResearch(unittest.TestCase):
    def test_success_has_the_shape_the_dashboard_expects(self):
        result = run_research("test topic", 5, finder=StubFinder(GOOD), analyst=StubAnalyst())
        self.assertEqual(set(result), {"papers", "analysis", "trace", "errors"})
        self.assertEqual(set(result["analysis"]), {"summary", "comparison", "gaps", "conclusion"})
        self.assertEqual(len(result["papers"]), 2)
        self.assertEqual(result["errors"], [])
        self.assertTrue(all({"step", "status", "detail"} <= set(row) for row in result["trace"]))

    def test_dashboard_storage_accepts_the_result(self):
        result = run_research("test topic", 5, finder=StubFinder(GOOD), analyst=StubAnalyst())
        papers = [storage.normalize_paper(p) for p in result["papers"]]
        analysis_ = storage.normalize_analysis(result["analysis"])
        self.assertEqual(papers[0]["year"], "2024")
        self.assertEqual(papers[0]["source"], "arXiv")
        self.assertTrue(analysis_["summary"] and analysis_["gaps"])
        record = {"topic": "test topic", "created_at": "2026-01-01T00:00:00", "analysis": analysis_,
                  "papers": papers, "metadata": {}, "notes": ""}
        self.assertIn("Paper A", storage.build_markdown_report(record))

    def test_dropped_papers_appear_as_errors_but_run_succeeds(self):
        raw = GOOD + ["garbage"]
        result = run_research("test topic", 5, finder=StubFinder(raw), analyst=StubAnalyst())
        self.assertEqual(len(result["papers"]), 2)
        self.assertEqual(len(result["errors"]), 1)

    def test_total_failure_returns_errors_instead_of_raising(self):
        result = run_research("test topic", 5, finder=StubFinder(GOOD, fail_times=99),
                              analyst=StubAnalyst(), retry_delay=0)
        self.assertEqual(result["papers"], [])
        self.assertIn("ModuleFailureError", result["errors"][0])
        self.assertTrue(result["trace"])

    def test_invalid_topic_returns_errors(self):
        result = run_research("", 5, finder=StubFinder(GOOD), analyst=StubAnalyst())
        self.assertIn("InvalidTopicError", result["errors"][0])

    def test_configuration_error_is_reported_cleanly(self):
        class NoKeyAnalyst:
            def analyze(self, topic, papers):
                raise ConfigurationError("GEMINI_API_KEY is not set")

        result = run_research("test topic", 5, finder=StubFinder(GOOD), analyst=NoKeyAnalyst())
        self.assertIn("GEMINI_API_KEY", result["errors"][0])

    def test_daily_quota_is_reported_once_without_retrying(self):
        from adapters import AnalystAdapter
        calls = {"n": 0}

        def out_of_quota(topic, papers):
            calls["n"] += 1
            raise RuntimeError("429 RESOURCE_EXHAUSTED PerDay quota. Please retry in 1h5m3s.")

        result = run_research("test topic", 5, finder=StubFinder(GOOD),
                              analyst=AnalystAdapter(analyze_fn=out_of_quota))
        self.assertEqual(calls["n"], 1)  # no wasted retries
        self.assertIn("QuotaExceededError", result["errors"][0])
        self.assertIn("1h5m", result["errors"][0])


if __name__ == "__main__":
    unittest.main()