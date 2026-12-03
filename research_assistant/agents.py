import re

from research_assistant import prompts
from research_assistant.clients import (
    LLM,
    Search,
    SearchResult,
    ServiceError,
    TruncatedError,
)
from research_assistant.state import MAX_DRAFTS, WorkflowState

RESULTS_USED = 3
SNIPPET_CHARS = 300
MIN_DRAFT_CHARS = 100
VERDICT_PATTERN = re.compile(
    r"verdict\s*:\s*(approved?|revised?)(?:\s*$|\s*[.!\-\u2013\u2014].*)",
    re.IGNORECASE,
)


def supervise(state: WorkflowState) -> dict:
    if not state["findings"]:
        return _decision("researcher", f"Research the topic: {state['topic']}")
    if not state["draft"]:
        return _decision("writer", "Write the first draft from the research")
    if state["verdict"] == "approved":
        return _decision("end", "The report passed review", "approved")
    if state["drafts_written"] >= MAX_DRAFTS:
        return _decision(
            "end",
            f"Draft limit of {MAX_DRAFTS} reached without approval",
            "limit_reached",
        )
    return _decision("writer", "Revise the draft using the review feedback")


def _decision(next_step: str, task: str, outcome: str = "") -> dict:
    return {"next_step": next_step, "task": task, "outcome": outcome}


def research(state: WorkflowState, llm: LLM, search: Search) -> dict:
    topic = state["topic"]
    try:
        results = search(topic)
    except ServiceError as error:
        return _without_research(str(error))
    if not results:
        return _without_research("The web search returned no usable results.")
    excerpts = format_results(results[:RESULTS_USED])
    request = prompts.RESEARCH_REQUEST.format(topic=topic, results=excerpts)
    try:
        return {"findings": [llm(prompts.RESEARCH_SYSTEM, request)]}
    except ServiceError as error:
        return {
            "findings": [excerpts],
            "warnings": [
                f"Summarising failed, so raw search excerpts are used. {error}"
            ],
        }


def _without_research(reason: str) -> dict:
    return {
        "findings": [prompts.NO_RESEARCH_NOTE],
        "unsourced": True,
        "warnings": [f"Continuing without web research. {reason}"],
    }
