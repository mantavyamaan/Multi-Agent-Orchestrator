"""Central registry for capability-driven tools."""
from pathlib import Path

from langchain_core.tools import tool
from langchain_community.tools.wikipedia.tool import WikipediaQueryRun
from langchain_community.utilities import WikipediaAPIWrapper

from src.config import settings
from src.memory.vectorstore import semantic_memory

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# 1. Search Tools
wiki = WikipediaQueryRun(api_wrapper=WikipediaAPIWrapper())

@tool
def web_search(query: str) -> str:
    """Use this to search the web for current events or facts."""
    try:
        from ddgs import DDGS
        hits = DDGS().text(query, max_results=5)
    except Exception as e:
        return f"Web search failed: {e}"
    if not hits:
        return "No web results found."
    return "\n\n".join(f"{h['title']}\n{h['href']}\n{h['body']}" for h in hits)

@tool
def wikipedia_search(query: str) -> str:
    """Use this to search Wikipedia for established knowledge."""
    try:
        return wiki.run(query)
    except Exception as e:
        return f"Wikipedia search failed: {e}"

# 2. FileSystem Tools
def _in_workspace(file_path: str) -> Path:
    """The real path of a file in the workspace folder. Anything outside it is refused.

    A model chooses these paths, and it may just have read a web page that tells it to open
    .env or to overwrite the source code.
    """
    root = (PROJECT_ROOT / settings.workspace_dir).resolve()
    path = (root / file_path).resolve()
    if not path.is_relative_to(root):
        raise PermissionError(f"{file_path} is outside the workspace folder. Use a relative path such as notes/summary.md.")
    return path

@tool
def write_file(file_path: str, content: str) -> str:
    """Write content to a file in the workspace folder. Use a relative path, such as notes/summary.md."""
    try:
        path = _in_workspace(file_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return f"Successfully wrote to {file_path}"
    except Exception as e:
        return f"Failed to write file: {e}"

@tool
def read_file(file_path: str) -> str:
    """Read a file from the workspace folder. Use a relative path, such as notes/summary.md."""
    try:
        return _in_workspace(file_path).read_text(encoding="utf-8")
    except Exception as e:
        return f"Failed to read file: {e}"

# 3. Memory Tools
@tool
def save_memory(content: str) -> str:
    """Save an important fact or finding to long-term semantic memory for future retrieval."""
    try:
        return f"Memory saved with ID {semantic_memory.save(content)}"
    except Exception as e:
        return f"Failed to save memory: {e}"

@tool
def search_memory(query: str) -> str:
    """Search long-term semantic memory for past facts or context.

    Returns the closest memories with their similarity (1 is the same meaning, 0 is unrelated).
    The closest ones can still be about something else, so check before you use them.
    """
    try:
        results = semantic_memory.search(query)
        if not results:
            return "There are no memories yet."
        return "\n\n".join(
            f"Memory {i} (similarity {m['similarity']:.2f}, saved {m['saved_at']}): {m['text']}"
            for i, m in enumerate(results, 1)
        )
    except Exception as e:
        return f"Failed to search memory: {e}"

# Capability Registry
TOOL_REGISTRY = {
    "Search": [web_search, wikipedia_search],
    "FileSystem": [write_file, read_file],
    "Memory": [save_memory, search_memory],
}

def get_tools_for_capabilities(capabilities: list[str]):
    """Fetch all LangChain tools associated with the requested capabilities."""
    tools = []
    for cap in capabilities:
        if cap in TOOL_REGISTRY:
            tools.extend(TOOL_REGISTRY[cap])
    return tools
