"""CLI entry point.

Usage:
    python -m src.main "Research LangGraph and write a script for it"

Prints the full execution trace (auditable path, PR-07) followed by the
final user-facing answer, hiding coordination noise unless --verbose.
"""

import argparse
import logging
import time
import uuid

from src.config import settings
from src.graph import build_graph, run_config
from src.llm import get_router_model, get_worker_model
from src.state import FINAL_STATUSES, initial_state

def run(task: str, verbose: bool = False) -> None:
    logging.basicConfig(
        level=logging.INFO if verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )

    task_id = str(uuid.uuid4())[:8]
    app = build_graph(get_router_model(), get_worker_model())
    config = run_config(task_id)

    print(f"\n=== Run {task_id} | mode={settings.mode} ===")
    print(f"Task: {task}\n")
    print("--- Execution trace ---")

    trace: list[str] = []
    timed_out = False
    deadline = time.monotonic() + settings.run_timeout_seconds
    for event in app.stream(initial_state(task, task_id), config=config):
        for node_name, update in event.items():
            trace.append(node_name)
            print(f"  -> {node_name}", end="")
            running = [t["id"] for t in (update or {}).get("tasks", {}).values() if t["status"] == "running"]
            if running:
                print(f"   [starts: {', '.join(running)}]", end="")
            print()
        if time.monotonic() > deadline:
            timed_out = True
            break
    final_state = app.get_state(config).values
    status = final_state.get("status")
    if timed_out and status not in FINAL_STATUSES:
        status = "stopped_timeout"

    trace.append("END")
    tasks = final_state.get("tasks", {})
    completed = sum(t["status"] == "completed" for t in tasks.values())
    print("\nObserved path: " + " -> ".join(["START"] + trace))
    print(f"Final status:  {status}")
    print(f"Tasks done:    {completed} of {len(tasks)} (limit {settings.max_steps})")
    print(f"Steps used:    {final_state.get('step_count')}")
    if final_state.get("errors"):
        print(f"Errors:        {final_state['errors']}")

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
    parser.add_argument("--verbose", action="store_true", help="Show log messages")
    args = parser.parse_args()
    run(args.task, verbose=args.verbose)
