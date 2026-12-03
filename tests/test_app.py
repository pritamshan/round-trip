from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from research_assistant import clients
from research_assistant.clients import ServiceError
from tests.conftest import REVISE, FakeLLM, FakeSearch

APP = str(Path(__file__).resolve().parent.parent / "app.py")


@pytest.fixture
def start_app(monkeypatch):
    def start(llm=None, search=None):
        monkeypatch.setenv("OPENROUTER_API_KEY", "or-secret")
        monkeypatch.setenv("TAVILY_API_KEY", "tv-secret")
        monkeypatch.setattr(
            clients, "build_llm", lambda settings: llm or FakeLLM()
        )
        monkeypatch.setattr(
            clients, "build_search", lambda settings: search or FakeSearch()
        )
        return AppTest.from_file(APP, default_timeout=30).run()

    return start


def submit(app, topic="solar power"):
    app.text_input[0].input(topic)
    return app.button[0].click().run()


def texts(elements):
    return " ".join(element.value for element in elements)


def supervisor_turns(app):
    return sum(s.value.endswith("Supervisor") for s in app.subheader)


def metrics(app):
    return {metric.label: metric.value for metric in app.metric}


def test_missing_keys_stop_the_app():
    app = AppTest.from_file(APP, default_timeout=30).run()
    assert not app.exception
    assert "OPENROUTER_API_KEY" in texts(app.error)
    assert len(app.text_input) == 0


def test_initial_screen(start_app):
    app = start_app()
    assert not app.exception
    assert app.slider[0].min == 6 and app.slider[0].max == 25
    assert app.slider[0].value == 15
    assert "API keys loaded" in texts(app.success)


def test_empty_topic(start_app):
    app = submit(start_app(), "   ")
    assert "Enter a research topic" in texts(app.error)
    assert len(app.metric) == 0


def test_successful_run_shows_report_and_statistics(start_app):
    app = submit(start_app())
    assert not app.exception
    assert "approved this report" in texts(app.success)
    assert "Draft number 1." in texts(app.markdown)
    assert metrics(app)["Drafts written"] == "1"
    assert metrics(app)["Research entries"] == "1"
    assert len(app.get("download_button")) == 1
    assert supervisor_turns(app) == 3


def test_results_survive_a_rerun(start_app):
    llm = FakeLLM()
    app = submit(start_app(llm))
    app.slider[0].set_value(20).run()
    assert not app.exception
    assert metrics(app)["Drafts written"] == "1"
    assert supervisor_turns(app) == 3
    assert len(llm.calls) == 3


def test_draft_limit_is_not_shown_as_approval(start_app):
    app = submit(start_app(FakeLLM(reviews=[REVISE])))
    assert not app.exception
    assert "not approved" in texts(app.warning)
    assert "approved this report" not in texts(app.success)
    assert metrics(app)["Drafts written"] == "3"


def test_search_failure_shows_unsourced_report(start_app):
    app = submit(start_app(search=FakeSearch(error=ServiceError("search down"))))
    assert not app.exception
    assert "search down" in texts(app.warning)
    assert "not backed by sources" in texts(app.warning)
    assert "approved this report" not in texts(app.success)
    assert len(app.get("download_button")) == 1


def test_error_details_are_shown_without_keys(start_app):
    failure = RuntimeError("boom or-secret tv-secret")
    app = submit(start_app(search=FakeSearch(error=failure)))
    assert not app.exception
    assert "No report was generated" in texts(app.error)
    details = texts(app.code)
    assert "RuntimeError" in details and "[redacted]" in details
    assert "or-secret" not in details and "tv-secret" not in details


def test_search_failure_step_does_not_claim_research(start_app):
    app = submit(start_app(search=FakeSearch(error=ServiceError("search down"))))
    shown = texts(app.markdown)
    assert "No web research" in shown
    assert "Research gathered" not in shown
    assert "do not present any statement" not in shown
    assert metrics(app)["Research entries"] == "0"


def test_critic_failure_shows_unapproved_draft(start_app):
    app = submit(start_app(FakeLLM(reviews=[ServiceError("critic down")])))
    assert "critic down" in texts(app.error)
    assert "latest unapproved draft" in texts(app.warning)
    assert len(app.get("download_button")) == 1


def test_new_empty_submission_clears_old_report(start_app):
    app = submit(start_app())
    app = submit(app, "")
    assert len(app.metric) == 0


def test_keys_never_appear_on_screen(start_app):
    app = submit(start_app())
    shown = texts(app.markdown) + texts(app.success) + texts(app.caption)
    assert "or-secret" not in shown and "tv-secret" not in shown
