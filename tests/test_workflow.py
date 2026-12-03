import pytest
from langchain_core.runnables.graph import Graph

import visualize_graph
from research_assistant.clients import ServiceError
from research_assistant.workflow import build_graph, run_research
from tests.conftest import APPROVE, REVISE, FakeLLM, FakeSearch

FIRST_PASS = [
    "supervisor",
    "researcher",
    "supervisor",
    "writer",
    "critiquer",
    "supervisor",
]


def run(llm, search=None, max_steps=15, on_step=None):
    graph = build_graph(llm, search or FakeSearch())
    return run_research(graph, "solar power", max_steps, on_step)


def nodes(result):
    return [node for node, _ in result.steps]


def test_first_draft_approved():
    llm, search = FakeLLM(), FakeSearch()
    result = run(llm, search)
    assert nodes(result) == FIRST_PASS
    assert result.error == ""
    assert result.state["outcome"] == "approved"
    assert len(result.state["findings"]) == 1
    assert len(search.queries) == 1
    assert len(llm.calls) == 3


def test_revision_then_approval():
    llm = FakeLLM(reviews=[REVISE, APPROVE])
    result = run(llm)
    assert result.state["outcome"] == "approved"
    assert result.state["drafts_written"] == 2
    assert len(result.steps) == 9
    assert "Add evidence" in [u for r, u in llm.calls if r == "writer"][1]


def test_draft_limit_ends_without_approval():
    llm = FakeLLM(reviews=[REVISE])
    result = run(llm)
    assert result.state["outcome"] == "limit_reached"
    assert result.state["verdict"] == "unreviewed"
    assert result.state["drafts_written"] == 3
    assert len(result.steps) == 12
    assert llm.count("writer") == 3 and llm.count("critic") == 2
    assert len(llm.calls) == 6


@pytest.mark.parametrize("reviews, steps", [([APPROVE], 6), ([REVISE], 12)])
def test_exact_step_limit_is_enough(reviews, steps):
    result = run(FakeLLM(reviews=reviews), max_steps=steps)
    assert result.error == ""
    assert len(result.steps) == steps


def test_step_limit_keeps_latest_draft():
    llm = FakeLLM(reviews=[REVISE])
    result = run(llm, max_steps=6)
    assert "limit of 6" in result.error
    assert result.state["draft"]
    assert result.state["outcome"] == ""
    assert len(result.steps) == 6
    assert len(llm.calls) == 3


def test_search_failure_still_produces_labelled_report():
    result = run(FakeLLM(), FakeSearch(error=ServiceError("search down")))
    assert result.error == ""
    assert result.state["draft"]
    assert result.state["unsourced"] is True
    assert "search down" in result.state["warnings"][0]


def test_progress_is_logged_to_terminal(capsys):
    run(FakeLLM())
    output = capsys.readouterr().out
    for name in ("SUPERVISOR", "RESEARCHER", "WRITER", "CRITIQUER", "Run finished"):
        assert name in output


def test_critic_failure_is_not_approval():
    result = run(FakeLLM(reviews=[ServiceError("critic down")]))
    assert result.error == "critic down"
    assert result.state["draft"]
    assert result.state["verdict"] == ""
    assert result.state["outcome"] == ""


def test_writer_failure_during_revision_keeps_previous_draft():
    class FailsSecondDraft(FakeLLM):
        def __call__(self, system, user):
            if "This is a revision" in user:
                raise ServiceError("writer down")
            return super().__call__(system, user)

    result = run(FailsSecondDraft(reviews=[REVISE]))
    assert result.error == "writer down"
    assert "Draft number 1." in result.state["draft"]


def test_unexpected_error_hides_details():
    result = run(FakeLLM(), FakeSearch(error=RuntimeError("secret detail")))
    assert "RuntimeError" in result.error
    assert "secret detail" not in result.error


def test_step_handler_receives_each_step():
    seen = []
    run(FakeLLM(), on_step=lambda number, node, update: seen.append((number, node)))
    assert seen == list(enumerate(FIRST_PASS, 1))


def test_runs_do_not_share_state():
    graph = build_graph(FakeLLM(), FakeSearch())
    first = run_research(graph, "one", 15)
    second = run_research(graph, "two", 15)
    assert len(first.state["findings"]) == len(second.state["findings"]) == 1
    assert second.state["topic"] == "two"


def test_graph_image_is_saved(monkeypatch, tmp_path):
    monkeypatch.setattr(Graph, "draw_mermaid_png", lambda self: b"png")
    target = visualize_graph.save_graph_image(tmp_path)
    assert target.name == "research_graph.png"
    assert target.read_bytes() == b"png"


def test_graph_falls_back_to_mermaid_text(monkeypatch, tmp_path):
    def fail(self):
        raise ValueError("offline")

    monkeypatch.setattr(Graph, "draw_mermaid_png", fail)
    target = visualize_graph.save_graph_image(tmp_path)
    text = target.read_text()
    assert target.name == "research_graph.mmd"
    for node in ("supervisor", "researcher", "writer", "critiquer"):
        assert node in text
