"""Shared state and reducers for DAG execution.

Reducer policy:
  messages       -> append (operator.add)
  errors         -> append
  step_count     -> sum (every node that runs adds 1, parallel workers included)
  tasks          -> merge (dict update by task ID)
  status         -> replace
"""

import operator
import uuid
from typing import Annotated, Literal, TypedDict

class AgentMessage(TypedDict):
    role: str
    name: str
    content: str

class TaskState(TypedDict):
    id: str
    description: str
    required_capabilities: list[str]
    dependencies: list[str]
    # "skipped" means that a task it depends on failed, so it never ran.
    status: Literal["pending", "running", "completed", "failed", "skipped"]
    result: str | None
    worker_name: str | None

def merge_tasks(left: dict[str, TaskState], right: dict[str, TaskState]) -> dict[str, TaskState]:
    """Merge tasks by updating status and results for existing IDs."""
    merged = left.copy()
    for k, v in right.items():
        merged[k] = v
    return merged

class MultiAgentState(TypedDict):
    messages: Annotated[list[AgentMessage], operator.add]
    task_id: str
    active_subtask_id: str
    step_count: Annotated[int, operator.add]
    status: str
    errors: Annotated[list[str], operator.add]
    
    # DAG state
    tasks: Annotated[dict[str, TaskState], merge_tasks]

# How a run can end. Anything other than "finished" means that some work is missing.
FINAL_STATUSES = (
    "finished",              # every task completed
    "finished_with_errors",  # some tasks failed, or were skipped because of a failure
    "failed",                # no usable plan, or no task completed
    "stopped_step_limit",    # MAX_STEPS tasks were started and more were waiting
    "stopped_error_limit",   # MAX_ERRORS tasks failed
    "stopped_timeout",       # RUN_TIMEOUT_SECONDS passed; such a run can be resumed
)

def new_task_id() -> str:
    # Runs are kept, so an ID must not come up twice, not even after many of them.
    return uuid.uuid4().hex[:12]

def initial_state(task: str, task_id: str) -> MultiAgentState:
    return {
        "messages": [{"role": "user", "name": "user", "content": task}],
        "task_id": task_id,
        "active_subtask_id": "",
        "step_count": 0,
        "status": "running",
        "errors": [],
        "tasks": {},
    }
