"""Retry helper with exponential backoff for flaky external modules."""
from __future__ import annotations

import time
from typing import Any, Callable, Optional, TypeVar

from controller.execution_log import ExecutionLog
from controller.models import ControllerError, ModuleFailureError

T = TypeVar("T")


def call_with_retry(
    func: Callable[..., T],
    *args: Any,
    attempts: int = 3,
    base_delay: float = 1.0,
    step: str = "call",
    log: Optional[ExecutionLog] = None,
    sleep: Callable[[float], None] = time.sleep,
    **kwargs: Any,
) -> T:
    """Call func(*args, **kwargs), retrying on any Exception.

    Waits base_delay, then 2x, then 4x... between attempts. After the final
    failure raises ModuleFailureError. `sleep` is injectable so tests run instantly.
    """
    if attempts < 1:
        raise ValueError("attempts must be at least 1")

    last_error: Optional[Exception] = None
    for attempt in range(1, attempts + 1):
        try:
            return func(*args, **kwargs)
        except ControllerError:
            raise  # deliberate errors (e.g. missing API key) will not fix themselves
        except Exception as exc:  # deliberate: any module crash must be contained
            last_error = exc
            if log is not None:
                log.record(step, "warning",
                           f"attempt {attempt}/{attempts} failed: {type(exc).__name__}: {exc}")
            if attempt < attempts:
                sleep(base_delay * (2 ** (attempt - 1)))

    raise ModuleFailureError(f"{step} failed after {attempts} attempts: {last_error}") from last_error
