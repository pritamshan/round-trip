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
