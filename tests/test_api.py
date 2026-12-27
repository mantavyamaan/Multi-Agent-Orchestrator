import json
import os
import time

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import MemorySaver

# Ensure we run in mock mode — must be set before importing src.api
os.environ.setdefault("AGENT_MODE", "mock")

from src.api import _sanitize_task, app
from src.config import settings
from src.llm import MockChatModel, MockResponse


@pytest.fixture(scope="module")
def client():
    """Inject MemorySaver so tests don't attempt AsyncSqliteSaver,
    which is incompatible with the synchronous TestClient event loop.
    """
    app.state.checkpointer_override = MemorySaver()
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c
    app.state.checkpointer_override = None



# ---------------------------------------------------------------------------
# Health & status endpoints
# ---------------------------------------------------------------------------

def test_health_returns_ok(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["mode"] == "mock"
    assert body["graph_ready"] is True


def test_status_returns_mode(client):
    res = client.get("/api/status")
    assert res.status_code == 200
    body = res.json()
    assert body["mode"] == "mock"
    assert "max_steps" in body
    assert "rate_limit" in body


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------

def test_run_rejects_empty_task(client):
    res = client.post("/api/run", json={"task": ""})
    assert res.status_code == 422


def test_run_rejects_whitespace_only_task(client):
    res = client.post("/api/run", json={"task": "   "})
    assert res.status_code == 422


def test_run_rejects_task_too_short(client):
    res = client.post("/api/run", json={"task": "hi"})
    assert res.status_code == 422


def test_run_rejects_task_too_long(client):
    res = client.post("/api/run", json={"task": "x" * 2001})
    assert res.status_code == 422


# ---------------------------------------------------------------------------
# Streaming execution
# ---------------------------------------------------------------------------

def _collect_events(response_text: str) -> list[dict]:
    """Parse SSE response body into a list of data JSON objects."""
    events = []
    for line in response_text.splitlines():
        if line.startswith("data: "):
            try:
                events.append(json.loads(line[6:]))
            except json.JSONDecodeError:
                pass
    return events


def test_run_streams_expected_nodes(client):
    """The mock plan has two tasks, the second waiting on the first."""
    res = client.post(
        "/api/run",
        json={"task": "Research LangGraph and write a script for it"},
        headers={"Accept": "text/event-stream"},
    )
    assert res.status_code == 200
    nodes = [e["node"] for e in _collect_events(res.text)]
    assert nodes == ["planner", "scheduler", "worker", "scheduler", "worker", "scheduler", "END"]


def test_run_end_event_contains_meta(client):
    """The END event must carry timing and step metadata."""
    res = client.post(
        "/api/run",
        json={"task": "Research LangGraph and write a script for it"},
    )
    events = _collect_events(res.text)
    meta = events[-1]["meta"]
    assert meta["step_count"] == len(events) - 1  # one step for every node that ran
    assert meta["status"] == "finished"
    assert meta["error_count"] == 0
    assert meta["elapsed_seconds"] >= 0


def test_run_end_event_contains_messages(client):
    """The END event update must include the message history and each task's result."""
    res = client.post(
        "/api/run",
        json={"task": "Research LangGraph and write a script for it"},
    )
    update = _collect_events(res.text)[-1]["update"]
    names = [m["name"] for m in update["messages"]]
    assert names == ["user", "Planner", "Worker-t1", "Worker-t2"]
    assert all(t["status"] == "completed" and t["result"] for t in update["tasks"].values())


def test_run_that_takes_too_long_is_stopped(client, monkeypatch):
    def slow(self, messages):
        time.sleep(0.6)
        return MockResponse("too late")

    monkeypatch.setattr(MockChatModel, "invoke", slow)
    monkeypatch.setattr(settings, "run_timeout_seconds", 0.3)
    res = client.post(
        "/api/run",
        json={"task": "Research LangGraph and write a script for it"},
    )
    end = _collect_events(res.text)[-1]
    assert end["meta"]["status"] == "stopped_timeout"
    assert end["meta"]["error_count"] == 1


# ---------------------------------------------------------------------------
# Input cleaning
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "Return true if x<5 and y>3 for every row",
    "Explain what List<String> means in Java",
    "Prove that a < b and b < c gives a < c",
])
def test_cleaning_keeps_comparisons_and_types(text):
    assert _sanitize_task(text) == text


def test_cleaning_removes_html_tags_and_control_characters():
    dirty = 'Write <b>this</b> <img src="x" onerror="alert(1)">down\x00 <script>now</script>'
    assert _sanitize_task(dirty) == "Write this down now"
