import json
import os
import threading

import httpx2
import pytest
import requests

from research_assistant import clients, config
from research_assistant.clients import ServiceError, build_llm, build_search
from research_assistant.config import (
    DEFAULT_MODEL,
    ConfigError,
    Settings,
    load_settings,
)

SETTINGS = Settings(openrouter_api_key="or-secret", tavily_api_key="tv-secret")
KEYS = {"OPENROUTER_API_KEY": "or-secret", "TAVILY_API_KEY": "tv-secret"}


def test_missing_keys_are_named():
    with pytest.raises(ConfigError) as caught:
        load_settings({"OPENROUTER_API_KEY": "  "})
    assert "OPENROUTER_API_KEY" in str(caught.value)
    assert "TAVILY_API_KEY" in str(caught.value)


def test_default_model_and_override():
    assert load_settings(KEYS).model == DEFAULT_MODEL
    changed = load_settings({**KEYS, "OPENROUTER_MODEL": "vendor/other:free"})
    assert changed.model == "vendor/other:free"


@pytest.mark.parametrize("model", ["vendor/paid", "openrouter/auto"])
def test_paid_models_are_refused(model):
    with pytest.raises(ConfigError, match="Only free models"):
        load_settings({**KEYS, "OPENROUTER_MODEL": model})


def test_env_file_edits_apply_without_restart(monkeypatch):
    config.ENV_FILE.write_text("OPENROUTER_API_KEY=\nTAVILY_API_KEY=\n")
    with pytest.raises(ConfigError):
        load_settings()
    config.ENV_FILE.write_text("OPENROUTER_API_KEY=first\nTAVILY_API_KEY=second\n")
    assert load_settings().openrouter_api_key == "first"
    monkeypatch.setenv("OPENROUTER_API_KEY", "from-process")
    assert load_settings().openrouter_api_key == "from-process"
    assert "TAVILY_API_KEY" not in os.environ


def test_terminal_prompt_for_missing_search_key(monkeypatch):
    monkeypatch.setattr(config.sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(config.getpass, "getpass", lambda prompt: " typed ")
    monkeypatch.setenv("TAVILY_API_KEY", "")
    config.prompt_for_search_key()
    assert os.environ["TAVILY_API_KEY"] == "typed"


def test_no_terminal_prompt_without_a_terminal(monkeypatch):
    monkeypatch.setattr(config.sys.stdin, "isatty", lambda: False, raising=False)
    monkeypatch.setattr(config.getpass, "getpass", lambda prompt: pytest.fail())
    config.prompt_for_search_key()
    assert "TAVILY_API_KEY" not in os.environ


def test_settings_repr_hides_keys():
    assert "secret" not in repr(SETTINGS)


def llm_with(handler):
    return build_llm(
        SETTINGS, http_client=httpx2.Client(transport=httpx2.MockTransport(handler))
    )


def completion(content, finish_reason="stop"):
    return {
        "id": "1",
        "object": "chat.completion",
        "created": 0,
        "model": DEFAULT_MODEL,
        "choices": [
            {
                "index": 0,
                "finish_reason": finish_reason,
                "message": {"role": "assistant", "content": content},
            }
        ],
    }


def test_llm_sends_expected_request():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx2.Response(200, json=completion(" hello "))

    assert llm_with(handler)("sys", "usr") == "hello"
    request = seen[0]
    body = json.loads(request.content)
    assert str(request.url) == "https://openrouter.ai/api/v1/chat/completions"
    assert request.headers["authorization"] == "Bearer or-secret"
    assert body["model"] == DEFAULT_MODEL
    assert body["max_tokens"] == 4096 and body["temperature"] == 0.3
    assert [m["role"] for m in body["messages"]] == ["system", "user"]


@pytest.mark.parametrize(
    "status, body, message",
    [
        (401, {"error": {"message": "bad"}}, "rejected the API key"),
        (429, {"error": {"message": "slow"}}, "rate limit"),
        (400, {"error": {"message": "bad or-secret"}}, "redacted"),
        (200, completion(""), "empty text"),
        (200, completion("partial", "length"), "length limit"),
            (200, completion("partial", "error"), "stopped before finishing"),
        (200, {"error": {"message": "upstream"}}, "request failed"),
    ],
)
def test_llm_failures_raise_without_leaking_key(status, body, message):
    def handler(request):
        return httpx2.Response(status, json=body, headers={"retry-after-ms": "0"})

    with pytest.raises(ServiceError, match=message) as caught:
        llm_with(handler)("sys", "usr")
    assert "or-secret" not in str(caught.value)


def fake_tavily(monkeypatch, status, body):
    sent = []

    def post(url, **kwargs):
        sent.append((url, kwargs))
        response = requests.Response()
        response.status_code = status
        response._content = json.dumps(body).encode()
        return response

    monkeypatch.setattr(requests, "post", post)
    return sent


def test_search_sends_expected_request_and_maps_results(monkeypatch):
    sent = fake_tavily(
        monkeypatch,
        200,
        {
            "results": [
                {"title": "A", "url": "http://example.com", "content": "text"},
                {"title": "Empty", "url": "http://example.com", "content": ""},
            ]
        },
    )
    results = build_search(SETTINGS)("q" * 900)
    url, kwargs = sent[0]
    body = kwargs["json"]
    assert url == "https://api.tavily.com/search"
    assert body["max_results"] == 5 and body["search_depth"] == "basic"
    assert body["include_answer"] is False
    assert len(body["query"]) == 400
    assert kwargs["headers"]["Authorization"] == "Bearer tv-secret"
    assert [r.title for r in results] == ["A"]


def test_search_with_no_results_returns_empty_list(monkeypatch):
    fake_tavily(monkeypatch, 200, {"results": []})
    assert build_search(SETTINGS)("topic") == []


def test_slow_search_times_out(monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(requests, "post", lambda url, **kwargs: release.wait(5))
    monkeypatch.setattr(clients, "SEARCH_TIMEOUT_SECONDS", 0.05)
    try:
        with pytest.raises(ServiceError, match="TimeoutError"):
            build_search(SETTINGS)("topic")
    finally:
        release.set()


@pytest.mark.parametrize("status", [401, 429, 500])
def test_search_failures_raise_without_leaking_key(monkeypatch, status):
    fake_tavily(monkeypatch, status, {"detail": {"error": "failed tv-secret"}})
    with pytest.raises(ServiceError, match="Tavily search failed") as caught:
        build_search(SETTINGS)("topic")
    assert "tv-secret" not in str(caught.value)
