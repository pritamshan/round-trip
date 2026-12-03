import operator
from typing import Annotated, Literal, TypedDict

MAX_DRAFTS = 3

Verdict = Literal["", "approved", "revise", "unreviewed"]
Route = Literal["", "researcher", "writer", "end"]
Outcome = Literal["", "approved", "limit_reached"]


class WorkflowState(TypedDict):
    topic: str
    findings: Annotated[list[str], operator.add]
    unsourced: bool
    warnings: Annotated[list[str], operator.add]
    draft: str
    drafts_written: int
    verdict: Verdict
    feedback: str
    next_step: Route
    task: str
    outcome: Outcome


def initial_state(topic: str) -> WorkflowState:
    return WorkflowState(
        topic=topic,
        findings=[],
        unsourced=False,
        warnings=[],
        draft="",
        drafts_written=0,
        verdict="",
        feedback="",
        next_step="",
        task="",
        outcome="",
    )
