import socket

import pytest

from research_assistant import config
from research_assistant.clients import SearchResult

LONG_DRAFT = "# Report\n\n" + "Evidence based sentence about the topic. " * 20
APPROVE = "VERDICT: APPROVE\nClear and well supported."
REVISE = "VERDICT: REVISE\n1. Add evidence to the analysis."


@pytest.fixture(autouse=True)
def isolate(monkeypatch, tmp_path):
    def refuse(*args, **kwargs):
        raise AssertionError("Tests must not open network connections")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(config, "ENV_FILE", tmp_path / ".env")
    for name in (
        "OPENROUTER_API_KEY",
        "TAVILY_API_KEY",
        "OPENROUTER_MODEL",
        "AUTHOR_NAME",
        "GITHUB_URL",
        "LINKEDIN_URL",
    ):
        monkeypatch.delenv(name, raising=False)


class FakeLLM:
    def __init__(self, reviews=(APPROVE,), summary="- Fact (http://example.com)"):
        self.reviews = list(reviews)
        self.summary = summary
        self.drafts = 0
        self.calls = []

    def __call__(self, system, user):
        role = _role(system)
        self.calls.append((role, user))
        if role == "research":
            return _reply(self.summary)
        if role == "writer":
            self.drafts += 1
            return f"{LONG_DRAFT}\n\nDraft number {self.drafts}."
        return _reply(self.reviews.pop(0) if len(self.reviews) > 1 else self.reviews[0])

    def count(self, role):
        return sum(1 for name, _ in self.calls if name == role)


def _role(system):
    if "reviewer" in system:
        return "critic"
    if "research notes. Use only" in system:
        return "research"
    return "writer"


def _reply(value):
    if isinstance(value, Exception):
        raise value
    return value


class FakeSearch:
    def __init__(self, results=None, error=None):
        self.results = (
            results
            if results is not None
            else [
                SearchResult(f"Source {n}", f"http://example.com/{n}", "x" * 500)
                for n in range(1, 6)
            ]
        )
        self.error = error
        self.queries = []

    def __call__(self, query):
        self.queries.append(query)
        if self.error:
            raise self.error
        return self.results
