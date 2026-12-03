import pytest

from research_assistant import agents
from research_assistant.clients import ServiceError, TruncatedError
from research_assistant.state import initial_state
from tests.conftest import LONG_DRAFT, FakeLLM, FakeSearch


def state(**changes):
    return {**initial_state("solar power"), **changes}


@pytest.mark.parametrize(
    "changes, route, outcome",
    [
        ({}, "researcher", ""),
        ({"findings": ["f"]}, "writer", ""),
        ({"findings": ["f"], "draft": "d", "drafts_written": 1}, "writer", ""),
        (
            {"findings": ["f"], "draft": "d", "verdict": "revise", "drafts_written": 2},
            "writer",
            "",
        ),
        (
            {"findings": ["f"], "draft": "d", "verdict": "approved", "drafts_written": 1},
            "end",
            "approved",
        ),
        (
            {"findings": ["f"], "draft": "d", "verdict": "unreviewed", "drafts_written": 3},
            "end",
            "limit_reached",
        ),
    ],
)
def test_supervisor_routes(changes, route, outcome):
    decision = agents.supervise(state(**changes))
    assert decision["next_step"] == route
    assert decision["outcome"] == outcome


def test_researcher_uses_three_truncated_results():
    llm, search = FakeLLM(), FakeSearch()
    update = agents.research(state(), llm, search)
    request = llm.calls[0][1]
    assert search.queries == ["solar power"]
    assert "Source 3" in request and "Source 4" not in request
    assert "x" * 300 + "..." in request and "x" * 301 not in request
    assert update["findings"] == [llm.summary]


@pytest.mark.parametrize(
    "search, reason",
    [
        (FakeSearch(results=[]), "no usable results"),
        (FakeSearch(error=ServiceError("search down")), "search down"),
    ],
)
def test_researcher_continues_with_labelled_gap(search, reason):
    llm = FakeLLM()
    update = agents.research(state(), llm, search)
    assert update["unsourced"] is True
    assert reason in update["warnings"][0]
    assert "No web research" in update["findings"][0]
    assert llm.calls == []


def test_writer_keeps_cut_off_draft_with_warning():
    def cut_off(system, user):
        raise TruncatedError("length limit", "partial draft")

    update = agents.write(state(findings=["note"]), cut_off)
    assert update["draft"] == "partial draft"
    assert "cut off" in update["warnings"][0]


def test_researcher_falls_back_to_excerpts_with_warning():
    llm = FakeLLM(summary=ServiceError("model down"))
    update = agents.research(state(), llm, FakeSearch())
    assert "Source 1" in update["findings"][0]
    assert "model down" in update["warnings"][0]


def test_writer_first_draft_has_no_revision_request():
    llm = FakeLLM()
    update = agents.write(state(findings=["note"]), llm)
    assert "This is a revision" not in llm.calls[0][1]
    assert update["drafts_written"] == 1


def test_writer_revision_includes_draft_and_feedback():
    llm = FakeLLM()
    update = agents.write(
        state(
            findings=["note"],
            draft="OLD {draft}",
            feedback="FIX {this}",
            verdict="revise",
            drafts_written=1,
        ),
        llm,
    )
    assert "OLD {draft}" in llm.calls[0][1] and "FIX {this}" in llm.calls[0][1]
    assert update["drafts_written"] == 2
    assert update["verdict"] == ""


def test_writer_rejects_blank_draft():
    with pytest.raises(ServiceError, match="empty draft"):
        agents.write(state(findings=["note"]), lambda system, user: "  \n ")


@pytest.mark.parametrize(
    "review, expected",
    [
        ("VERDICT: APPROVE\nStrong.", "approved"),
        ("**VERDICT:** APPROVE", "approved"),
        ("\n verdict: approve.", "approved"),
        ("VERDICT: REVISE\n1. Fix", "revise"),
        ("NOT APPROVED", None),
        ("This cannot be approved yet.", None),
        ("VERDICT: APPROVE is not possible", None),
        ("Some preamble\nVERDICT: APPROVE", "approved"),
        ("VERDICT: APPROVE - strong evidence", "approved"),
        ("VERDICT: APPROVE. Clear structure.", "approved"),
        ("## Verdict: Approved\nGood.", "approved"),
        ("[VERDICT: APPROVE]", "approved"),
        ("VERDICT: REVISE - weak evidence", "revise"),
        ("VERDICT: NOT APPROVED", None),
        ("VERDICT: APPROVE\nVERDICT: REVISE", None),
        ("", None),
    ],
)
def test_verdict_parsing(review, expected):
    assert agents.parse_verdict(review) == expected


def test_unreadable_verdict_never_approves():
    update = agents.critique(
        state(draft=LONG_DRAFT, drafts_written=1), FakeLLM(reviews=["APPROVED"])
    )
    assert update["verdict"] == "revise"
    assert update["warnings"]


def test_short_draft_is_sent_back_without_model_call():
    llm = FakeLLM()
    update = agents.critique(state(draft="short", drafts_written=1), llm)
    assert update["verdict"] == "revise"
    assert llm.calls == []


def test_last_draft_is_not_reviewed_or_approved():
    llm = FakeLLM()
    update = agents.critique(state(draft=LONG_DRAFT, drafts_written=3), llm)
    assert update["verdict"] == "unreviewed"
    assert llm.calls == []
