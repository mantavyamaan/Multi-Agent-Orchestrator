"""Worker Node: Dynamically binds tools and executes a subtask."""

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.errors import GraphRecursionError
from langgraph.prebuilt import create_react_agent
from src.errors import ControlledNodeFailure, invoke_with_retry
from src.state import MultiAgentState
from src.tools.registry import get_tools_for_capabilities

WORKER_PROMPT = """You are executing a subtask within a larger DAG execution.
Do your best to complete the task using your tools. Return a clear, comprehensive final answer.
If you could not do something, or a tool failed, say so instead of making up a result."""

def _text(content) -> str:
    """Some providers return a list of content blocks instead of a string."""
    if isinstance(content, str):
        return content
    parts = [b if isinstance(b, str) else b.get("text", "") for b in content]
    return "\n".join(p for p in parts if p)

def _task_message(state: MultiAgentState, task: dict) -> str:
    objective = next((m["content"] for m in state.get("messages", []) if m["role"] == "user"), "")
    lines = [f"Overall objective: {objective}"] if objective else []
    for dep_id in task["dependencies"]:
        dep = state["tasks"].get(dep_id)
        if dep and dep["result"]:
            lines.append(f"Result of task {dep_id} ({dep['description']}):\n{dep['result']}")
    lines.append(f"Your task ({task['id']}): {task['description']}")
    lines.append(f"Capabilities you have: {', '.join(task['required_capabilities']) or 'none'}")
    return "\n\n".join(lines)

def make_worker_node(llm):
    def worker_node(state: MultiAgentState):
        subtask_id = state.get("active_subtask_id")
        if not subtask_id:
            return {}
            
        task = state["tasks"][subtask_id]
        
        # 1. Discover tools dynamically
        tools = get_tools_for_capabilities(task["required_capabilities"])
        
        # 2. Execute using a dynamic ReAct agent
        messages = [SystemMessage(content=WORKER_PROMPT), HumanMessage(content=_task_message(state, task))]
        is_mock = getattr(llm, "is_mock", False)

        def execute() -> str:
            if tools and not is_mock:
                agent = create_react_agent(llm, tools=tools)
                return _text(agent.invoke({"messages": messages})["messages"][-1].content)
            return _text(llm.invoke(messages).content)

        # 3. Update task state
        updated_task = task.copy()
        updated_task["worker_name"] = "DynamicWorker"
        try:
            updated_task["result"] = invoke_with_retry(execute, f"worker-{subtask_id}", give_up_on=(GraphRecursionError,))
        except ControlledNodeFailure as exc:
            # One failed task must not take down the tasks that don't depend on it.
            updated_task["status"] = "failed"
            return {
                "tasks": {subtask_id: updated_task},
                "step_count": 1,
                "errors": [f"Task {subtask_id}: {exc}"],
                "messages": [{"role": "system", "name": f"Worker-{subtask_id}", "content": f"Task {subtask_id} failed:\n{exc}"}]
            }

        updated_task["status"] = "completed"
        return {
            "tasks": {subtask_id: updated_task},
            "step_count": 1,
            "messages": [{"role": "system", "name": f"Worker-{subtask_id}", "content": f"Task {subtask_id} completed:\n{updated_task['result']}"}]
        }
        
    return worker_node
