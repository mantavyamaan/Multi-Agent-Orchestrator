"""Error classification and bounded retry (report §7.6).

Retries are always bounded — uncontrolled retries amplify cost and outages.
The nodes are synchronous functions, which LangGraph runs in worker threads, so
the waiting between attempts does not block the FastAPI event loop.
"""

import logging
import time
from typing import Any, Callable

logger = logging.getLogger(__name__)

MAX_RETRIES = 2
BACKOFF_SECONDS = 1.5


class ControlledNodeFailure(Exception):
    """Raised when a node cannot continue after bounded recovery attempts."""


def invoke_with_retry(fn: Callable[[], Any], node_name: str, give_up_on: tuple[type[Exception], ...] = ()) -> Any:
    """Bounded retry with a growing pause between attempts.

    Errors listed in give_up_on would only repeat, so they end the attempts at once.
    """
    last_exc: Exception | None = None
    for attempt in range(1 + MAX_RETRIES):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            logger.warning(
                "node=%s attempt=%d/%d error=%s",
                node_name, attempt + 1, 1 + MAX_RETRIES, exc,
            )
            if isinstance(exc, give_up_on):
                break
            if attempt < MAX_RETRIES:
                time.sleep(BACKOFF_SECONDS * (attempt + 1))
    raise ControlledNodeFailure(
        f"{node_name} failed after {attempt + 1} attempts: {last_exc}"
    ) from last_exc
