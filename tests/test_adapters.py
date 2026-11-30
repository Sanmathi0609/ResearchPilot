import unittest
from unittest import mock

from controller.models import Paper
from adapters import AnalystAdapter, FinderAdapter
from controller.models import QuotaExceededError

# [FIXTURE] A tiny hand-written Atom feed in arXiv's format, used ONLY to check that
# the REAL research_finder.parse_papers output is accepted by the controller.
# Entry 2 repeats entry 1's id on purpose, to check de-duplication.
FIXTURE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/0000.00001v1</id>
    <published>2024-01-02T00:00:00Z</published>
    <title>[FIXTURE] Title One</title>
    <summary>[FIXTURE] abstract one.</summary>
    <author><name>Test Author</name></author>
  </entry>
  <entry>
    <id>http://arxiv.org/abs/0000.00001v1</id>
    <published>2024-01-02T00:00:00Z</published>
    <title>[FIXTURE] Title One again</title>
    <summary>[FIXTURE] duplicate.</summary>
    <author><name>Test Author</name></author>
  </entry>
</feed>"""


class TestFinderAdapter(unittest.TestCase):
    def test_real_finder_output_is_accepted_by_controller(self):
        import research_finder
        with mock.patch.object(research_finder, "search_arxiv", return_value=FIXTURE_XML):
            raw = FinderAdapter(max_results=5).find_papers("any topic")
        self.assertEqual(len(raw), 1)  # duplicate removed
        paper = Paper.from_raw(raw[0])
        self.assertEqual(paper.source, "arXiv")
        self.assertEqual(paper.published, "2024-01-02")
        self.assertEqual(paper.authors, ("Test Author",))

    def test_network_failure_is_raised_not_swallowed(self):
        import research_finder
        with mock.patch.object(research_finder, "search_arxiv", return_value=None):
            with self.assertRaises(ConnectionError):
                FinderAdapter().find_papers("any topic")


class TestAnalystAdapter(unittest.TestCase):
    def test_papers_are_converted_to_plain_dicts(self):
        seen = {}

        def fake_analyze(topic, papers):
            seen["topic"], seen["papers"] = topic, papers
            return {"summary": "ok"}

        paper = Paper("T", "A", "https://x.org", ("Au",), "2024-01-02", "arXiv")
        result = AnalystAdapter(analyze_fn=fake_analyze).analyze("topic", [paper])
        self.assertEqual(result, {"summary": "ok"})
        self.assertEqual(seen["papers"][0]["authors"], ["Au"])
        self.assertEqual(seen["papers"][0]["title"], "T")

    # [FIXTURE] Shaped like the real Gemini errors seen in a run log; not a live API response.
    DAILY = ("429 RESOURCE_EXHAUSTED. quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier "
             "Please retry in 2h41m26.54s.")
    PER_MINUTE = "429 RESOURCE_EXHAUSTED. quotaId: GenerateRequestsPerMinutePerProjectPerModel-FreeTier"

    def test_daily_quota_error_becomes_short_non_retryable_error(self):
        def out_of_quota(topic, papers):
            raise RuntimeError(self.DAILY)

        paper = Paper("T", "A")
        with self.assertRaises(QuotaExceededError) as ctx:
            AnalystAdapter(analyze_fn=out_of_quota).analyze("topic", [paper])
        self.assertIn("2h41m", str(ctx.exception))
        self.assertLess(len(str(ctx.exception)), 400)

    def test_per_minute_429_stays_retryable(self):
        def too_fast(topic, papers):
            raise RuntimeError(self.PER_MINUTE)

        with self.assertRaises(RuntimeError):
            AnalystAdapter(analyze_fn=too_fast).analyze("topic", [Paper("T", "A")])


if __name__ == "__main__":
    unittest.main()