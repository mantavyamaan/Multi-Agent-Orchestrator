# Multi-Agent Orchestrator

> **🌐 [Try the Live Demo →](https://mantavyamaan.github.io/Multi-Agent-Orchestrator/demo)**

**Production-grade** Enterprise AI Agentic Runtime built on LangGraph.
The orchestrator leverages a **Map-Reduce DAG architecture** where a master **Planner** dynamically splits user objectives into dependent subtasks. A **Scheduler** analyzes the dependency graph and dispatches tasks to parallel **Workers**. Workers dynamically bind tools from a centralized registry based on their assigned capabilities, receive the results of the tasks theirs depends on, and can use long-term semantic memory powered by ChromaDB.

## Architecture

```
START → Planner ─→ Scheduler ─┬─(Send)→ Worker (Search)     ─┐
                              ├─(Send)→ Worker (FileSystem) ─┼→ Scheduler → END
                              └─(Send)→ Worker (Memory)     ─┘
```

### Components
1. **Planner (`src/nodes/planner.py`)**: Uses Structured Outputs to break the user's objective into an optimized Directed Acyclic Graph (DAG) of atomic sub-tasks with strict dependencies. A plan with a cycle, an unknown dependency or a repeated ID is refused, and the Planner tries again with the reason (three attempts in all). It knows the task limit of a run, and is asked for a shorter plan if it goes over.
2. **Scheduler (`src/nodes/scheduler.py`)**: Analyzes the graph state and dispatches ready tasks in parallel to generic workers using the LangGraph `Send` API. If a task fails, only the tasks that need its result are skipped. The runtime works in waves: the next tasks start when the slowest task of the current wave is done.
3. **Parallel Workers (`src/nodes/worker.py`)**: A dynamic execution environment (ReAct agent) that automatically binds required tools (Search, FileSystem, Memory) on the fly to complete a task. It sees the overall objective and the results of the tasks that its own task depends on.
4. **Tool Registry (`src/tools/registry.py`)**: Central repository of agent capabilities: web search (DuckDuckGo) and Wikipedia, reading and writing files in the `workspace` folder, saving and searching memories.
5. **Semantic Memory (`src/memory/vectorstore.py`)**: Local ChromaDB collection that workers can save facts to and search by meaning, also in later runs. Each hit comes with its similarity, because the closest memory can still be about something else. The same fact is kept once.

### Session Persistence
The state of every run is saved to a local `checkpoints.db` after each step, with LangGraph's `AsyncSqliteSaver`. A run that was cut off by a crash, a restart, or the time limit can go on from its last checkpoint. Tasks that were done are not repeated, and a task that was cut off starts again.

```bash
curl http://localhost:8000/api/runs/<run ID>                  # what a run has done so far
curl -N -X POST http://localhost:8000/api/runs/<run ID>/resume   # go on with it, as a stream of events
python -m src.main --resume <run ID>                          # the same in the terminal
```

The run ID is in the `X-Run-ID` header of `/api/run`, in the server log, and in the terminal. On the web page, **History** opens a saved run, and **Go on with this run** resumes one that was cut off.

## Quick Start

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Unix/Mac
pip install -r requirements.txt
cp .env.example .env
```

### Web UI (recommended)

```bash
python -m src.api
```
Open `http://localhost:8000` — watch the DAG resolve in real-time with live trace, agent cards, and formatted results.

### CLI

```bash
python -m src.main "Research LangGraph and write a script for it" --verbose
```

### 🧠 Switching to Live LLM Mode (Real AI)

By default, the application runs in **Mock Mode** (`AGENT_MODE=mock`), which uses a deterministic dummy model. It is perfect for testing the UI and seeing how the orchestrator graphs route tasks. To make the agents actually think, write code, and execute your real prompts, switch to **Live Mode**.

1. **Create the Environment File**
   ```bash
   cp .env.example .env
   ```

2. **Configure the `.env` File**
   Open the `.env` file and set:
   - `AGENT_MODE=live`
   - `MODEL_PROVIDER=openai` (or `anthropic`, etc.)
   - `ROUTER_MODEL_NAME` (makes the plan) and `WORKER_MODEL_NAME` (does the tasks), with names from that provider
   - Add your API key (e.g. `OPENAI_API_KEY=sk-...`)

3. **Restart the Server**
   ```bash
   python -m src.api
   ```

## Security & Safety Limits

| Layer | Implementation | Purpose |
|---|---|---|
| HTTP Headers | `Content-Security-Policy`, `X-Frame-Options` | Prevents XSS and clickjacking attacks |
| Frontend | `DOMPurify` | Sanitizes all LLM markdown before DOM insertion |
| DAG Cycles | `ExecutionPlan` check | Refuses plans whose tasks wait on each other, so a run can't loop |
| Run Limits | `MAX_STEPS`, `MAX_ERRORS`, `RUN_TIMEOUT_SECONDS` | Stops a run after too many tasks, failures or seconds, and says so |
| Retries | `src/errors.py` | Three attempts per task, with a pause between them |
| Hallucination Prevention | Pydantic Schemas | Forces the Planner to emit strict structured JSON |
| Tool Isolation | Dynamic Registry | Workers are only granted the specific tools requested by the Planner |
| File Access | `WORKSPACE_DIR` | Workers can only read and write files in this folder (`workspace` by default), so a web page can't talk them into opening `.env` |

## How a run ends

| Status | Meaning |
|---|---|
| `finished` | Every task completed |
| `finished_with_errors` | Some tasks failed, or were skipped because they needed a failed one |
| `failed` | There was no usable plan, or no task completed |
| `stopped_step_limit`, `stopped_error_limit`, `stopped_timeout` | A safety limit stopped the run |

A saved run that has none of these is `running`, or `interrupted` if nothing is working on it. Only an interrupted run can be resumed, and that includes one that the time limit stopped. A model call that is under way at that moment still ends in the background.

The step count is the number of nodes that ran: planner, scheduler and workers.

## Testing

```bash
python -m pytest
```

The tests use stand-in models, so they need no API key.

## Project Structure

```
Multi-Agent Orchestrator/
├── src/
│   ├── api.py          # FastAPI server (SSE streaming)
│   ├── config.py       # pydantic-settings
│   ├── errors.py       # Bounded retries
│   ├── graph.py        # LangGraph StateGraph assembly (Map-Reduce)
│   ├── llm.py          # Model factories (Mock & Live)
│   ├── schemas.py      # Pydantic Schemas (ExecutionPlan, SubTask)
│   ├── state.py        # Shared state + reducers
│   ├── runs.py         # Follows a run to its end, saved runs, resuming
│   ├── main.py         # CLI entry point
│   ├── memory/
│   │   └── vectorstore.py # ChromaDB integration
│   ├── tools/
│   │   └── registry.py    # Search, FileSystem, and Memory tools
│   └── nodes/
│       ├── planner.py
│       ├── scheduler.py
│       └── worker.py
├── static/
│   ├── index.html      # App shell
│   ├── style.css       # Black and silver look
│   ├── scene.js        # 3D scene, WebGL2 without libraries
│   ├── api.js          # Reads the stream of events from the service
│   └── app.js          # The screen
├── checkpoints.db      # LangGraph state persistence
├── tests/              # API, DAG, resume and tool tests
├── workspace/          # Files that workers write
└── chroma_db/          # Semantic Memory vector database
```
