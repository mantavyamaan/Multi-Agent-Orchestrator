"""CLI entry point.

Usage:
    python -m src.main "Research LangGraph and write a script for it"
    python -m src.main --resume <run ID>

Prints the full execution trace (auditable path, PR-07) followed by the
final user-facing answer, hiding coordination noise unless --verbose.
"""

import argparse
import asyncio
import contextlib
import logging

from src.config import settings
from src.graph import _get_async_checkpointer, build_graph
from src.llm import get_router_model, get_worker_model
from src.runs import CannotResume, check_resumable, follow_run
from src.state import initial_state, new_task_id

async def run(task: str, resume: str | None = None) -> None:
    async with _get_async_checkpointer() or contextlib.nullcontext() as checkpointer:
        app = build_graph(get_router_model(), get_worker_model(), checkpointer=checkpointer)
        task_id = resume or new_task_id()
        if resume:
            await check_resumable(app, resume)
        print(f"\n=== Run {task_id} | mode={settings.mode} ===")
        print("Going on from the last checkpoint\n" if resume else f"Task: {task}\n")
        await _follow(app, task_id, None if resume else initial_state(task, task_id))

async def _follow(app, task_id: str, state) -> None:
    print("--- Execution trace ---")
    trace: list[str] = []
    final_state: dict = {}
    async for node_name, update in follow_run(app, task_id, state):
        if node_name == "END":
            final_state = update
            break
        trace.append(node_name)
        print(f"  -> {node_name}", end="")
        running = [t["id"] for t in update.get("tasks", {}).values() if t["status"] == "running"]
        if running:
            print(f"   [starts: {', '.join(running)}]", end="")
        print()
    status = final_state.get("status")

    trace.append("END")
    tasks = final_state.get("tasks", {})
    completed = sum(t["status"] == "completed" for t in tasks.values())
    print("\nObserved path: " + " -> ".join(["START" if state else "RESUMED"] + trace))
    print(f"Final status:  {status}")
    print(f"Tasks done:    {completed} of {len(tasks)} (limit {settings.max_steps})")
    print(f"Steps used:    {final_state.get('step_count')}")
    if final_state.get("errors"):
        print(f"Errors:        {final_state['errors']}")
    if status == "stopped_timeout":
        print(f"Go on with it: python -m src.main --resume {task_id}")

    # User-facing output: what each task produced, not routing noise
    print("\n--- Final output ---")
    for t in tasks.values():
        print(f"\n[{t['id']}: {t['description']}]\n{t['result'] or '(' + t['status'] + ')'}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Planner, scheduler and parallel workers")
    parser.add_argument(
        "task",
        nargs="?",
        default="Research LangGraph and write a script for it",
        help="Natural-language objective (PR-01)",
    )
    parser.add_argument("--resume", metavar="RUN_ID", help="Go on with an interrupted run instead of starting one")
    parser.add_argument("--verbose", action="store_true", help="Show log messages")
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )
    try:
        asyncio.run(run(args.task, resume=args.resume))
    except (LookupError, CannotResume) as exc:
        parser.error(str(exc))
