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


def format_results(results: list[SearchResult]) -> str:
    return "\n\n---\n\n".join(
        f"**{item.title}**\n\nSource: {item.url}\n\n{_snippet(item.content)}"
        for item in results
    )


def _snippet(content: str) -> str:
    if len(content) <= SNIPPET_CHARS:
        return content
    return content[:SNIPPET_CHARS] + "..."


def write(state: WorkflowState, llm: LLM) -> dict:
    request = prompts.WRITER_REQUEST.format(
        topic=state["topic"], research="\n\n".join(state["findings"])
    )
    if state["draft"]:
        request += prompts.REVISION_REQUEST.format(
            draft=state["draft"], feedback=state["feedback"]
        )
    warnings = []
    try:
        draft = llm(prompts.WRITER_SYSTEM, request).strip()
    except TruncatedError as error:
        draft = error.text.strip()
        warnings.append(f"This draft may be cut off. {error}")
    if not draft:
        raise ServiceError("The writer produced an empty draft.")
    return {
        "draft": draft,
        "drafts_written": state["drafts_written"] + 1,
        "verdict": "",
        "warnings": warnings,
    }


def critique(state: WorkflowState, llm: LLM) -> dict:
    if state["drafts_written"] >= MAX_DRAFTS:
        return {
            "verdict": "unreviewed",
            "feedback": "This is the last allowed draft, so it was not reviewed.",
        }
    if len(state["draft"]) < MIN_DRAFT_CHARS:
        return {
            "verdict": "revise",
            "feedback": "1. The draft is far too short. Write the complete report.",
        }
    request = prompts.CRITIC_REQUEST.format(
        topic=state["topic"], draft=state["draft"]
    )
    review = llm(prompts.CRITIC_SYSTEM, request)
    verdict = parse_verdict(review)
    if verdict is None:
        return {
            "verdict": "revise",
            "feedback": review,
            "warnings": [
                "The reviewer gave no readable verdict, so the draft was not approved."
            ],
        }
    return {"verdict": verdict, "feedback": review}


def parse_verdict(review: str) -> str | None:
    found = set()
    for line in review.splitlines():
        cleaned = line.replace("*", "").strip().strip("#_`>[] ")
        match = VERDICT_PATTERN.fullmatch(cleaned)
        if match:
            word = match.group(1).lower()
            found.add("approved" if word.startswith("approve") else "revise")
    return found.pop() if len(found) == 1 else None
