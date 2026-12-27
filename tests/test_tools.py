"""Tests for the tools that live workers can use."""

import sys
import types

import pytest
from chromadb import EmbeddingFunction

import src.memory.vectorstore as vectorstore
import src.tools.registry as registry


class LengthEmbedding(EmbeddingFunction):
    """Stands in for the real embedding model, so that the test needs no download."""

    def __init__(self):
        pass

    def __call__(self, input):
        return [[float(len(text)), 1.0] for text in input]


def test_a_saved_memory_can_be_found_again(tmp_path, monkeypatch):
    monkeypatch.setattr(vectorstore, "_DB_PATH", str(tmp_path))
    memory = vectorstore.SemanticMemory()
    memory.collection = memory.client.create_collection("test_memory", embedding_function=LengthEmbedding())
    monkeypatch.setattr(registry, "semantic_memory", memory)
    assert registry.save_memory.invoke({"content": "LangGraph 1.0 is out"}).startswith("Memory saved")
    assert "LangGraph 1.0 is out" in registry.search_memory.invoke({"query": "LangGraph"})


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
