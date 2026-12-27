"""Planner Node: Generates the execution DAG."""

import logging
import time

from langchain_core.messages import HumanMessage, SystemMessage
from src.config import settings
from src.errors import BACKOFF_SECONDS, MAX_RETRIES
from src.state import MultiAgentState
from src.schemas import ExecutionPlan

logger = logging.getLogger(__name__)

PLANNER_PROMPT = """You are the master Task Planner for an enterprise agentic runtime.
Your job is to break down the user's objective into a highly optimized Directed Acyclic Graph (DAG) of sub-tasks.

You have access to the following capabilities that you can assign to tasks:
- "Search": Web and Wikipedia search
- "FileSystem": Reading and writing files in the workspace folder
- "Memory": Saving and retrieving long-term semantic context

CRITICAL RULES:
1. Output MUST be a valid ExecutionPlan matching the schema.
2. Break the work down into atomic, highly parallelizable tasks where possible.
3. If Task B depends on Task A, explicitly list Task A's ID in Task B's `dependencies`. Task B then receives Task A's result.
4. Be lean: do not create unnecessary steps, and never more than {max_steps} tasks.
5. The user reads the results of the tasks. If the objective asks for one answer that needs several tasks, end with a task that depends on them and writes that answer.
"""

def make_planner_node(llm):
    # Bind the structured output schema to the LLM
    planner_llm = llm.with_structured_output(ExecutionPlan)

    def planner_node(state: MultiAgentState):
        # state["messages"] holds plain dicts (AgentMessage), so turn them into LangChain messages.
        lc_msgs = [SystemMessage(content=PLANNER_PROMPT.format(max_steps=settings.max_steps))]
        for m in state.get("messages", []):
            lc_msgs.append(HumanMessage(content=m["content"]))

        plan, problem = None, None
        for attempt in range(1 + MAX_RETRIES):
            try:
                answer = planner_llm.invoke(lc_msgs)
                if answer is None:
                    raise ValueError("the model returned no plan")
                # Keep a plan that is only too long: if no shorter one comes, the scheduler
                # still runs its first MAX_STEPS tasks and says that it stopped there.
                plan = answer
                if len(plan.tasks) > settings.max_steps:
                    raise ValueError(f"it has {len(plan.tasks)} tasks, and a run may start {settings.max_steps} at most")
                break
            except Exception as exc:  # noqa: BLE001 - a provider error or a plan that isn't a DAG
                problem = exc
                logger.warning("node=planner attempt=%d/%d error=%s", attempt + 1, 1 + MAX_RETRIES, exc)
                # Say what was wrong, so that the next try can fix it.
                lc_msgs.append(HumanMessage(content=f"That plan could not be used: {exc}\nReturn a corrected ExecutionPlan."))
                if attempt < MAX_RETRIES:
                    time.sleep(BACKOFF_SECONDS * (attempt + 1))

        if plan is None:
            error = f"Planner: no usable plan after {1 + MAX_RETRIES} attempts: {problem}"
            return {
                "status": "failed",
                "step_count": 1,
                "errors": [error],
                "messages": [{"role": "system", "name": "Planner", "content": error}],
            }

        # Convert plan into our TaskState dictionary
        task_dict = {}
        for t in plan.tasks:
            task_dict[t.id] = {
                "id": t.id,
                "description": t.description,
                "required_capabilities": t.required_capabilities,
                "dependencies": t.dependencies,
                "status": "pending",
                "result": None,
                "worker_name": None
            }
            
        return {
            "tasks": task_dict,
            "status": "planned",
            "step_count": 1,
            "messages": [{"role": "system", "name": "Planner", "content": f"Generated DAG of {len(task_dict)} tasks."}]
        }

    return planner_node
