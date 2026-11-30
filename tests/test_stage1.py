import json
import unittest

from controller.execution_log import ExecutionLog
from controller.models import MalformedDataError, Paper


class TestPaper(unittest.TestCase):
    def test_valid_paper(self):
        p = Paper.from_raw({"title": " T ", "abstract": "A", "authors": ["X"]})
        self.assertEqual(p.title, "T")          # whitespace trimmed
        self.assertEqual(p.authors, ("X",))

    def test_rejects_non_dict(self):
        with self.assertRaises(MalformedDataError):
            Paper.from_raw("not a dict")

    def test_rejects_missing_abstract(self):
        with self.assertRaises(MalformedDataError):
            Paper.from_raw({"title": "T"})

    def test_rejects_bad_authors(self):
        with self.assertRaises(MalformedDataError):
            Paper.from_raw({"title": "T", "abstract": "A", "authors": [1, 2]})


class TestExecutionLog(unittest.TestCase):
    def test_records_and_serializes(self):
        log = ExecutionLog()
        log.record("find_papers", "started", "topic=test")
        data = json.loads(log.to_json())
        self.assertEqual(data[0]["step"], "find_papers")
        self.assertEqual(len(log.entries), 1)


if __name__ == "__main__":
    unittest.main()
