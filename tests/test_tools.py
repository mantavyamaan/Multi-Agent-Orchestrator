"""Tests for the tools that live workers can use."""

import sys
import types

import pytest
from chromadb import EmbeddingFunction

import src.memory.vectorstore as vectorstore
import src.tools.registry as registry
from src.config import settings


class TopicEmbedding(EmbeddingFunction):
    """Stands in for the real embedding model, so that the test needs no download.
    Like the real one, it returns vectors of length 1: here one direction for each topic."""

    TOPICS = ("LangGraph", "coffee", "rain")

    def __init__(self):
        pass

    def __call__(self, input):
        return [[float(topic in text) for topic in self.TOPICS] for text in input]


@pytest.fixture
def memory(tmp_path, monkeypatch):
    monkeypatch.setattr(vectorstore, "_DB_PATH", str(tmp_path))
    memory = vectorstore.SemanticMemory()
    memory.collection = memory.client.create_collection("test_memory", embedding_function=TopicEmbedding())
    monkeypatch.setattr(registry, "semantic_memory", memory)
    return memory


def test_a_saved_memory_can_be_found_again(memory):
    assert registry.search_memory.invoke({"query": "LangGraph"}) == "There are no memories yet."
    assert registry.save_memory.invoke({"content": "LangGraph 1.0 is out"}).startswith("Memory saved")
    assert "LangGraph 1.0 is out" in registry.search_memory.invoke({"query": "LangGraph"})


def test_a_memory_says_how_close_it_is(memory):
    for text in ("LangGraph 1.0 is out", "Asha likes coffee"):
        memory.save(text)
    found = {item["text"]: item["similarity"] for item in memory.search("news about LangGraph")}
    assert found["LangGraph 1.0 is out"] == pytest.approx(1)
    assert found["Asha likes coffee"] == pytest.approx(0)


def test_the_same_fact_is_kept_once(memory):
    assert memory.save("LangGraph 1.0 is out") == memory.save("LangGraph 1.0 is out")
    assert len(memory.search("LangGraph")) == 1


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    folder = tmp_path / "workspace"
    monkeypatch.setattr(settings, "workspace_dir", str(folder))
    return folder


def test_files_are_written_to_the_workspace_and_read_back(workspace):
    assert registry.write_file.invoke({"file_path": "notes/a.md", "content": "été"}).startswith("Successfully")
    assert (workspace / "notes" / "a.md").read_text(encoding="utf-8") == "été"
    assert registry.read_file.invoke({"file_path": "notes/a.md"}) == "été"


@pytest.mark.parametrize("path", ["../secret.txt", "notes/../../secret.txt", "/etc/hostname"])
def test_files_outside_the_workspace_are_refused(workspace, tmp_path, path):
    (tmp_path / "secret.txt").write_text("key")
    assert "outside the workspace" in registry.read_file.invoke({"file_path": path})
    assert "outside the workspace" in registry.write_file.invoke({"file_path": path, "content": "x"})
    assert (tmp_path / "secret.txt").read_text() == "key"


def test_a_link_does_not_lead_out_of_the_workspace(workspace, tmp_path):
    (tmp_path / "secret.txt").write_text("key")
    workspace.mkdir()
    (workspace / "link").symlink_to(tmp_path / "secret.txt")
    assert "outside the workspace" in registry.read_file.invoke({"file_path": "link"})


def _fake_search(monkeypatch, text):
    monkeypatch.setitem(sys.modules, "ddgs", types.SimpleNamespace(DDGS=lambda: types.SimpleNamespace(text=text)))


def test_web_search_returns_titles_links_and_text(monkeypatch):
    _fake_search(monkeypatch, lambda query, max_results: [{"title": "T", "href": "https://example.com", "body": f"about {query}"}])
    assert registry.web_search.invoke({"query": "LangGraph"}) == "T\nhttps://example.com\nabout LangGraph"


def test_web_search_says_when_it_failed(monkeypatch):
    def broken(query, max_results):
        raise RuntimeError("no network")
    _fake_search(monkeypatch, broken)
    assert registry.web_search.invoke({"query": "LangGraph"}) == "Web search failed: no network"


@pytest.mark.parametrize("capabilities,count", [([], 0), (["Search"], 2), (["Search", "Memory"], 4)])
def test_workers_get_only_the_tools_they_asked_for(capabilities, count):
    assert len(registry.get_tools_for_capabilities(capabilities)) == count
