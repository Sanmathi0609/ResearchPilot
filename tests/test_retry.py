import unittest

from controller.models import ConfigurationError, ModuleFailureError
from controller.retry import call_with_retry


class TestRetry(unittest.TestCase):
    def test_success_first_try(self):
        self.assertEqual(call_with_retry(lambda: "ok", sleep=lambda s: None), "ok")

    def test_recovers_after_failures_with_backoff(self):
        state = {"n": 0}
        sleeps: list[float] = []

        def flaky():
            state["n"] += 1
            if state["n"] < 3:
                raise ConnectionError("down")
            return "ok"

        result = call_with_retry(flaky, attempts=3, base_delay=0.5, sleep=sleeps.append)
        self.assertEqual(result, "ok")
        self.assertEqual(sleeps, [0.5, 1.0])  # exponential backoff

    def test_gives_up_after_all_attempts(self):
        def always_fails():
            raise ConnectionError("down")

        with self.assertRaises(ModuleFailureError):
            call_with_retry(always_fails, attempts=3, sleep=lambda s: None)

    def test_configuration_error_is_not_retried(self):
        calls = {"n": 0}

        def misconfigured():
            calls["n"] += 1
            raise ConfigurationError("no API key")

        with self.assertRaises(ConfigurationError):
            call_with_retry(misconfigured, attempts=3, sleep=lambda s: None)
        self.assertEqual(calls["n"], 1)


if __name__ == "__main__":
    unittest.main()
