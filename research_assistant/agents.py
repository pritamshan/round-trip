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
