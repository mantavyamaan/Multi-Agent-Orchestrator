"""Scheduler Node: Analyzes dependencies and triggers parallel workers."""

from langgraph.types import Send
from src.config import settings
from src.state import FINAL_STATUSES, MultiAgentState

def _end(tasks: dict, updates: dict, status: str, error: str | None = None) -> dict:
    result = {"tasks": updates, "status": status, "step_count": 1}
    if error:
        result["errors"] = [error]
    return result

def scheduler_node(state: MultiAgentState):
    tasks = dict(state.get("tasks", {}))

    # 1. No plan: the planner has already recorded why.
    if not tasks:
        return _end(tasks, {}, "failed")

    # 2. A task whose dependency failed can never run. Skip it, and the tasks after it.
    updates = {}
    found = True
    while found:
        found = False
        for t_id, t in tasks.items():
            if t["status"] == "pending" and any(
                tasks[d]["status"] in ("failed", "skipped") for d in t["dependencies"] if d in tasks
            ):
                tasks[t_id] = updates[t_id] = {**t, "status": "skipped"}
                found = True

    statuses = [t["status"] for t in tasks.values()]
    failed = statuses.count("failed")

    # 3. Nothing is waiting any more: the run is over.
    if "pending" not in statuses:
        if all(s == "completed" for s in statuses):
            return _end(tasks, updates, "finished")
        return _end(tasks, updates, "finished_with_errors" if "completed" in statuses else "failed")

    # 4. Find tasks that are ready to run (pending, and all deps are completed)
    ready_tasks = [
        t for t in tasks.values()
        if t["status"] == "pending"
        and all(d in tasks and tasks[d]["status"] == "completed" for d in t["dependencies"])
    ]
    if not ready_tasks:
        stuck = ", ".join(t_id for t_id, t in tasks.items() if t["status"] == "pending")
        return _end(tasks, updates, "finished_with_errors" if "completed" in statuses else "failed",
                    f"Scheduler: these tasks can never start, because what they wait for never completes: {stuck}")

    # 5. Safety limits
    if failed >= settings.max_errors:
        return _end(tasks, updates, "stopped_error_limit",
                    f"Scheduler: stopped after {failed} failed tasks (MAX_ERRORS={settings.max_errors}).")
    started = len(statuses) - statuses.count("pending") - statuses.count("skipped")
    room = settings.max_steps - started
    if room <= 0:
        return _end(tasks, updates, "stopped_step_limit",
                    f"Scheduler: stopped after starting {started} tasks (MAX_STEPS={settings.max_steps}).")

    # 6. Mark ready tasks as 'running'
    for t in ready_tasks[:room]:
        updates[t["id"]] = {**t, "status": "running"}

    return {
        "tasks": updates,
        "status": "scheduling",
        "step_count": 1
    }

def route_from_scheduler(state: MultiAgentState):
    """LangGraph conditional edge from Scheduler."""
    if state.get("status") in FINAL_STATUSES:
        return "finish"
    
    tasks = state.get("tasks", {})
    objective = next((m["content"] for m in state.get("messages", []) if m["role"] == "user"), "")

    # Map-Reduce: Send parallel payloads to the worker node. A worker sees only what is
    # sent to it, so the results that its task depends on go along.
    sends = []
    for t in tasks.values():
        if t["status"] == "running":
            needed = {d: tasks[d] for d in t["dependencies"]}
            sends.append(Send("worker", {
                "active_subtask_id": t["id"],
                "tasks": {**needed, t["id"]: t},
                "messages": [{"role": "user", "name": "user", "content": objective}],
            }))

    return sends
