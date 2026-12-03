import json

import httpx2

from research_assistant.clients import build_llm, build_search
from research_assistant.config import Settings
from research_assistant.workflow import build_graph, run_research
from tests.conftest import APPROVE, LONG_DRAFT, REVISE
from tests.test_config_and_clients import completion, fake_tavily


def test_full_workflow_through_real_adapters(monkeypatch):
    settings = Settings(openrouter_api_key="or-secret", tavily_api_key="tv-secret")
    replies = ["- Note (http://example.com)", LONG_DRAFT, REVISE, LONG_DRAFT, APPROVE]
    urls = []

    def handler(request):
        urls.append(str(request.url))
        assert json.loads(request.content)["model"].endswith(":free")
        return httpx2.Response(200, json=completion(replies.pop(0)))

    sent = fake_tavily(
        monkeypatch,
        200,
        {"results": [{"title": "A", "url": "http://example.com", "content": "text"}]},
    )
    graph = build_graph(
        build_llm(
            settings,
            http_client=httpx2.Client(transport=httpx2.MockTransport(handler)),
        ),
        build_search(settings),
    )

    result = run_research(graph, "solar power", 15)

    assert result.error == ""
    assert result.state["outcome"] == "approved"
    assert result.state["drafts_written"] == 2
    assert replies == []
    assert set(urls) == {"https://openrouter.ai/api/v1/chat/completions"}
    assert [url for url, _ in sent] == ["https://api.tavily.com/search"]
