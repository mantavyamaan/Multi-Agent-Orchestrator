"""Structured output contracts for DAG execution.

Pydantic checks the shape of the Planner's answer, and ExecutionPlan checks that
the tasks really form a DAG: unique IDs, known dependencies and no cycle.
"""

from typing import Literal

from pydantic import BaseModel, Field, model_validator

# The names of the tool groups in src/tools/registry.py.
Capability = Literal["Search", "FileSystem", "Memory"]

class SubTask(BaseModel):
    id: str = Field(description="Unique ID for this subtask (e.g., 't1').")
    description: str = Field(description="Detailed instruction of what needs to be done.")
    required_capabilities: list[Capability] = Field(description="Tools required. Leave empty if the task needs none.")
    dependencies: list[str] = Field(description="List of task IDs that must complete before this runs.")

class ExecutionPlan(BaseModel):
    """The Planner's generated DAG of tasks."""
    tasks: list[SubTask] = Field(description="List of subtasks forming the execution DAG.")

    @model_validator(mode="after")
    def must_be_a_dag(self) -> "ExecutionPlan":
        if not self.tasks:
            raise ValueError("the plan has no tasks")
        ids = [t.id for t in self.tasks]
        repeated = sorted({i for i in ids if ids.count(i) > 1})
        if repeated:
            raise ValueError(f"task IDs are used more than once: {', '.join(repeated)}")
        for t in self.tasks:
            unknown = [d for d in t.dependencies if d not in ids]
            if unknown:
                raise ValueError(f"task {t.id} depends on tasks that don't exist: {', '.join(unknown)}")
        # Kahn's algorithm: keep removing tasks whose dependencies are all gone.
        # Whatever can't be removed is part of a cycle, or waits on one.
        waiting = {t.id: set(t.dependencies) for t in self.tasks}
        while free := [i for i, needs in waiting.items() if not needs]:
            for i in free:
                del waiting[i]
            for needs in waiting.values():
                needs.difference_update(free)
        if waiting:
            raise ValueError(f"these tasks wait on each other in a cycle: {', '.join(sorted(waiting))}")
        return self
