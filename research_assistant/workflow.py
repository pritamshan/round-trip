import traceback
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from langgraph.graph import END, START, StateGraph

from research_assistant import agents
from research_assistant.clients import LLM, Search, ServiceError
from research_assistant.state import WorkflowState, initial_state

MIN_STEPS = 6
MAX_STEPS = 25
DEFAULT_STEPS = 15

StepHandler = Callable[[int, str, dict], None]


@dataclass(frozen=True)
class RunResult:
    state: WorkflowState
    steps: list[tuple[str, dict]]
    error: str = ""
    details: str = ""


def describe(node: str, update: dict) -> str:
    if node == "supervisor":
        return f"next: {update['next_step']} | {update['task']}"
    if node == "researcher":
        return f"found: {update['findings'][-1][:100]}..."
    if node == "writer":
        return f"draft {update['drafts_written']}: {len(update['draft'])} characters"
    return f"verdict: {update['verdict']} | {update['feedback'][:100]}..."


def log(message: str) -> None:
    print(message, flush=True)


def build_graph(llm: LLM, search: Search):
    graph = StateGraph(WorkflowState)
    graph.add_node("supervisor", agents.supervise)
    graph.add_node("researcher", partial(agents.research, llm=llm, search=search))
    graph.add_node("writer", partial(agents.write, llm=llm))
    graph.add_node("critiquer", partial(agents.critique, llm=llm))
    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges(
        "supervisor",
        lambda state: state["next_step"],
        {"researcher": "researcher", "writer": "writer", "end": END},
    )
    graph.add_edge("researcher", "supervisor")
    graph.add_edge("writer", "critiquer")
    graph.add_edge("critiquer", "supervisor")
    return graph.compile()


def run_research(
    graph, topic: str, max_steps: int, on_step: StepHandler | None = None
) -> RunResult:
    state = initial_state(topic)
    steps: list[tuple[str, dict]] = []
    error = ""
    details = ""
    log(f"\nResearch started: {topic}")
    try:
        stream = graph.stream(
            state,
            {"recursion_limit": max_steps + 1},
            stream_mode=["updates", "values"],
        )
        for mode, chunk in stream:
            if mode == "values":
                state = chunk
                if len(steps) >= max_steps and state["next_step"] != "end":
                    error = (
                        f"Stopped at the limit of {max_steps} workflow steps "
                        "before the report was finished."
                    )
                    break
                continue
            for node, update in chunk.items():
                steps.append((node, update))
                log(f"[{len(steps)}] {node.upper()} {describe(node, update)}")
                for warning in update.get("warnings", []):
                    log(f"    warning: {warning}")
                if on_step:
                    on_step(len(steps), node, update)
    except ServiceError as failure:
        error = str(failure)
        details = traceback.format_exc()
    except Exception as failure:
        error = f"Unexpected {type(failure).__name__} while running the workflow."
        details = traceback.format_exc()
    log(f"Run stopped: {error}" if error else "Run finished.")
    return RunResult(state=state, steps=steps, error=error, details=details)
