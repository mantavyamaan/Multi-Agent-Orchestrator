"""A run that was cut off goes on after a restart, from the last checkpoint on disk."""

import threading

import pytest
from fastapi.testclient import TestClient

import src.api as api
import src.graph
from src.config import settings
from src.llm import MockChatModel, MockResponse
from tests.test_api import _collect_events

TASK = {"task": "Research LangGraph and write a script for it"}


@pytest.fixture
def server(tmp_path, monkeypatch):
    """Starts the real app on a real SQLite file. Every start is a fresh one, like after a crash."""
    monkeypatch.setattr(src.graph, "_DB_PATH", str(tmp_path / "checkpoints.db"))
    monkeypatch.setattr(api.app.state, "checkpointer_override", None, raising=False)
    monkeypatch.setattr(api.limiter, "enabled", False)
    return lambda: TestClient(api.app)


@pytest.fixture
def asked(monkeypatch):
    """Which tasks the workers asked the model for. The second one hangs until `go` is set."""
    calls, go = [], threading.Event()

    def answer(self, messages):
        task = "t2" if "Your task (t2)" in messages[-1].content else "t1"
        calls.append(task)
        if task == "t2":
            go.wait(5)
        return MockResponse(f"result of {task}")

    monkeypatch.setattr(MockChatModel, "invoke", answer)
    yield calls, go
    go.set()


def test_an_interrupted_run_goes_on_after_a_restart(server, asked, monkeypatch):
    calls, go = asked
    monkeypatch.setattr(settings, "run_timeout_seconds", 1)
    with server() as client:
        response = client.post("/api/run", json=TASK)
        run_id = response.headers["X-Run-ID"]
        end = _collect_events(response.text)[-1]
        assert (end["meta"]["status"], end["meta"]["task_id"]) == ("stopped_timeout", run_id)
    assert calls == ["t1", "t2"]

    go.set()
    with server() as client:
        saved = client.get(f"/api/runs/{run_id}").json()
        assert saved["status"] == "interrupted"
        assert saved["tasks"]["t1"]["result"] == "result of t1"
        events = _collect_events(client.post(f"/api/runs/{run_id}/resume").text)
        assert [event["node"] for event in events] == ["worker", "scheduler", "END"]
        assert events[-1]["meta"]["status"] == "finished"
        assert client.get(f"/api/runs/{run_id}").json()["status"] == "finished"
    assert calls == ["t1", "t2", "t2"]  # The first task was done, so it wasn't repeated.


def test_only_an_interrupted_run_can_be_resumed(server):
    with server() as client:
        run_id = client.post("/api/run", json=TASK).headers["X-Run-ID"]
        assert client.post(f"/api/runs/{run_id}/resume").status_code == 409
        assert client.post("/api/runs/unknown/resume").status_code == 404
        assert client.get("/api/runs/unknown").status_code == 404
