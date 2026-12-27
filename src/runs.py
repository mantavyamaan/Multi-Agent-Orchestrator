"""Follow one run to its end, from the start or from where it stopped.

The API and the command line both use this, so a run behaves the same in either.
"""

import asyncio
import time
from typing import Any, AsyncIterator

from src.config import settings
from src.graph import run_config
from src.state import FINAL_STATUSES, MultiAgentState

# Runs that this process is working on right now.
_active: set[str] = set()


class CannotResume(Exception):
    """The run is already over, or still going."""


async def load_run(app: Any, task_id: str) -> dict[str, Any] | None:
    """The saved state of a run, or None if there is no such run.

    A run that has no final status and that nobody is working on was interrupted: by the
    time limit, by "Stop", or because the server went down.
    """
    snapshot = await app.aget_state(run_config(task_id))
    if not snapshot.values:
        return None
    state = dict(snapshot.values)
    if state.get("status") not in FINAL_STATUSES:
        state["status"] = "running" if task_id in _active else "interrupted"
    return state


async def check_resumable(app: Any, task_id: str) -> None:
    state = await load_run(app, task_id)
    if state is None:
        raise LookupError(f"There is no run {task_id}.")
    if state["status"] != "interrupted":
        raise CannotResume(f"Run {task_id} can't be resumed: its status is {state['status']}.")


async def follow_run(app: Any, task_id: str, state: MultiAgentState | None) -> AsyncIterator[tuple[str, dict]]:
    """Yield (node, update) for every node that finishes, and ("END", final state) last.

    Without a state, the run goes on from its last checkpoint. Tasks that had finished are
    not repeated; a task that was cut off starts again.
    """
    config = run_config(task_id)
    deadline = time.monotonic() + settings.run_timeout_seconds
    timed_out = False
    _active.add(task_id)
    try:
        events = app.astream(state, config=config)
        while True:
            left = deadline - time.monotonic()
            try:
                event = await asyncio.wait_for(anext(events), timeout=max(0.0, left))
            except StopAsyncIteration:
                break
            except asyncio.TimeoutError:
                timed_out = True
                break
            for node_name, update in event.items():
                yield node_name, update or {}

        final = dict((await app.aget_state(config)).values)
        if timed_out and final.get("status") not in FINAL_STATUSES:
            final["status"] = "stopped_timeout"
            final["errors"] = [*final.get("errors", []),
                               f"Stopped after {settings.run_timeout_seconds} seconds (RUN_TIMEOUT_SECONDS)."]
        yield "END", final
    finally:
        _active.discard(task_id)
