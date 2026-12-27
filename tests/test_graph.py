"""Tests for the DAG runtime: planning, scheduling, results, failures and limits."""

import re
import threading

import pytest
from pydantic import ValidationError

import src.errors
import src.nodes.planner
from src.config import settings
from src.graph import build_graph, run_config
from src.llm import MockChatModel, MockResponse
from src.nodes.scheduler import scheduler_node
from src.schemas import ExecutionPlan, SubTask
from src.state import initial_state


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(src.errors, "BACKOFF_SECONDS", 0)
    monkeypatch.setattr(src.nodes.planner, "BACKOFF_SECONDS", 0)


def sub(task_id, *dependencies):
    return SubTask(id=task_id, description=f"Do {task_id}", required_capabilities=[], dependencies=list(dependencies))


class FakeModel(MockChatModel):
    """Plays both roles. `plans` are returned in turn; an exception in the list is raised."""

    def __init__(self, *plans, fails=()):
        super().__init__()
        self.plans, self.fails, self.prompts, self.lock = list(plans), set(fails), {}, threading.Lock()

    def with_structured_output(self, schema):
        model = self

        class Planner:
            def invoke(self, messages):
                model.planner_messages = messages
                plan = model.plans.pop(0) if len(model.plans) > 1 else model.plans[0]
                if isinstance(plan, Exception):
                    raise plan
                return plan
        return Planner()

    def invoke(self, messages):
        text = messages[-1].content
        task_id = re.search(r"Your task \((\w+)\)", text).group(1)
        with self.lock:
            self.prompts[task_id] = text
        if task_id in self.fails:
            raise RuntimeError("provider is down")
        return MockResponse(f"result of {task_id}")


def run(model, task="Research LangGraph and write a script for it"):
    app = build_graph(model, model)
    config = run_config("test")
    trace = []
    for event in app.stream(initial_state(task, "test"), config=config):
        trace.extend(event.keys())
    return trace, app.get_state(config).values


# ---------------------------------------------------------------------------
# The normal path
# ---------------------------------------------------------------------------

def test_mock_run_follows_the_plan():
    trace, state = run(MockChatModel())
    assert trace == ["planner", "scheduler", "worker", "scheduler", "worker", "scheduler"]
    assert state["status"] == "finished"
    assert state["step_count"] == len(trace)


def test_diamond_runs_the_middle_in_parallel():
    trace, state = run(FakeModel(ExecutionPlan(tasks=[sub("a"), sub("b", "a"), sub("c", "a"), sub("d", "b", "c")])))
    assert trace == ["planner", "scheduler", "worker", "scheduler", "worker", "worker", "scheduler", "worker", "scheduler"]
    assert state["step_count"] == len(trace)  # parallel workers are counted one by one


def test_a_task_receives_the_results_it_depends_on():
    model = FakeModel(ExecutionPlan(tasks=[sub("a"), sub("b"), sub("c", "a")]))
    run(model, "Build the thing")
    assert "result of a" in model.prompts["c"]
    assert "result of b" not in model.prompts["c"]
    assert all("Overall objective: Build the thing" in p for p in model.prompts.values())


# ---------------------------------------------------------------------------
# Plans that are not a DAG
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("tasks,problem", [
    ([], "no tasks"),
    ([sub("a"), sub("a")], "more than once"),
    ([sub("a", "ghost")], "don't exist"),
    ([sub("a", "a")], "cycle"),
    ([sub("start"), sub("a", "b"), sub("b", "c"), sub("c", "a")], "cycle: a, b, c"),
])
def test_bad_plans_are_refused(tasks, problem):
    with pytest.raises(ValidationError, match=problem):
        ExecutionPlan(tasks=tasks)


def test_planner_tries_again_with_the_reason():
    model = FakeModel(ValueError("tasks wait on each other"), ExecutionPlan(tasks=[sub("a")]))
    _, state = run(model)
    assert state["status"] == "finished"
    assert "tasks wait on each other" in model.planner_messages[-1].content


def test_planner_asks_for_a_shorter_plan(monkeypatch):
    monkeypatch.setattr(settings, "max_steps", 2)
    model = FakeModel(ExecutionPlan(tasks=[sub("a"), sub("b"), sub("c")]), ExecutionPlan(tasks=[sub("a"), sub("b")]))
    _, state = run(model)
    assert state["status"] == "finished"
    assert "never more than 2 tasks" in model.planner_messages[0].content
    assert "it has 3 tasks" in model.planner_messages[-1].content


def test_run_without_a_plan_ends_as_failed():
    trace, state = run(FakeModel(ValueError("provider returned invalid structured output")))
    assert trace == ["planner", "scheduler"]
    assert state["status"] == "failed"
    assert "invalid structured output" in state["errors"][0]


# ---------------------------------------------------------------------------
# Failures and limits
# ---------------------------------------------------------------------------

def test_failure_skips_only_the_tasks_that_need_it():
    plan = ExecutionPlan(tasks=[sub("a"), sub("b"), sub("c", "a"), sub("d", "c"), sub("e", "b")])
    _, state = run(FakeModel(plan, fails=["a"]))
    assert {i: t["status"] for i, t in state["tasks"].items()} == {
        "a": "failed", "b": "completed", "c": "skipped", "d": "skipped", "e": "completed"}
    assert state["status"] == "finished_with_errors"
    assert len(state["errors"]) == 1


def test_run_where_everything_fails_is_not_called_finished():
    _, state = run(FakeModel(ExecutionPlan(tasks=[sub("a"), sub("b", "a")]), fails=["a"]))
    assert state["status"] == "failed"


def test_step_limit_stops_the_run(monkeypatch):
    monkeypatch.setattr(settings, "max_steps", 3)
    chain = [sub("t0")] + [sub(f"t{i}", f"t{i - 1}") for i in range(1, 6)]
    _, state = run(FakeModel(ExecutionPlan(tasks=chain)))
    assert state["status"] == "stopped_step_limit"
    assert sum(t["status"] == "completed" for t in state["tasks"].values()) == 3


def test_longest_allowed_chain_finishes():
    chain = [sub("t0")] + [sub(f"t{i}", f"t{i - 1}") for i in range(1, settings.max_steps)]
    _, state = run(FakeModel(ExecutionPlan(tasks=chain)))
    assert state["status"] == "finished"


def test_error_limit_stops_the_run(monkeypatch):
    monkeypatch.setattr(settings, "max_errors", 2)
    plan = ExecutionPlan(tasks=[sub("a"), sub("b"), sub("c"), sub("d", "c")])
    _, state = run(FakeModel(plan, fails=["a", "b"]))
    assert state["status"] == "stopped_error_limit"
    assert state["tasks"]["d"]["status"] == "pending"


def test_scheduler_never_starts_a_task_with_an_unknown_dependency():
    task = {**sub("a", "ghost").model_dump(), "status": "pending", "result": None, "worker_name": None}
    update = scheduler_node({"tasks": {"a": task}})
    assert update["status"] == "failed"
    assert "never start" in update["errors"][0]
