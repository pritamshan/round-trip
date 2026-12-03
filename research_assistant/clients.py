from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import openai
from langchain_core.tools import ToolException
from langchain_openai import ChatOpenAI
from langchain_tavily import TavilySearch

from research_assistant.config import Settings

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
TEMPERATURE = 0.3
MAX_TOKENS = 4096
LLM_TIMEOUT_SECONDS = 120
SEARCH_TIMEOUT_SECONDS = 60
SEARCH_RESULTS = 5
MAX_QUERY_CHARS = 400


class ServiceError(Exception):
    pass


class TruncatedError(ServiceError):
    def __init__(self, message: str, text: str):
        super().__init__(message)
        self.text = text


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    content: str


LLM = Callable[[str, str], str]
Search = Callable[[str], list[SearchResult]]


def redact(text: str, *secrets: str) -> str:
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[redacted]")
    return text


def build_llm(settings: Settings, http_client=None) -> LLM:
    model = ChatOpenAI(
        model=settings.model,
        api_key=settings.openrouter_api_key,
        base_url=OPENROUTER_BASE_URL,
        temperature=TEMPERATURE,
        extra_body={"max_tokens": MAX_TOKENS},
        timeout=LLM_TIMEOUT_SECONDS,
        max_retries=2,
        use_responses_api=False,
        http_client=http_client,
    )

    def complete(system: str, user: str) -> str:
        try:
            response = model.invoke([("system", system), ("human", user)])
        except openai.AuthenticationError as error:
            raise ServiceError(
                "OpenRouter rejected the API key. Check OPENROUTER_API_KEY."
            ) from error
        except openai.RateLimitError as error:
            raise ServiceError(
                "OpenRouter rate limit reached. Free models allow a limited "
                "number of requests per minute and per day. Wait, then retry."
            ) from error
        except Exception as error:
            detail = redact(str(error), settings.openrouter_api_key)
            raise ServiceError(f"OpenRouter request failed: {detail}") from error

        text = str(response.text).strip()
        if not text:
            raise ServiceError(f"The model '{settings.model}' returned empty text.")
        finish_reason = response.response_metadata.get("finish_reason")
        if finish_reason == "length":
            raise TruncatedError(
                f"The model '{settings.model}' reached its length limit.", text
            )
        if finish_reason == "error":
            raise ServiceError(
                f"The model '{settings.model}' stopped before finishing."
            )
        return text

    return complete


def build_search(settings: Settings) -> Search:
    tool = TavilySearch(
        tavily_api_key=settings.tavily_api_key,
        max_results=SEARCH_RESULTS,
        topic="general",
        search_depth="basic",
        include_answer=False,
        include_raw_content=False,
        handle_tool_error=False,
    )

    def search(query: str) -> list[SearchResult]:
        pool = ThreadPoolExecutor(max_workers=1)
        try:
            request = {"query": query[:MAX_QUERY_CHARS]}
            response = pool.submit(tool.invoke, request).result(
                timeout=SEARCH_TIMEOUT_SECONDS
            )
            if "error" in response:
                raise response["error"]
        except ToolException:
            return []
        except Exception as error:
            detail = redact(str(error), settings.tavily_api_key)
            raise ServiceError(
                f"Tavily search failed ({type(error).__name__}): {detail}"
            ) from error
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
        return [
            SearchResult(
                title=item.get("title") or "Untitled",
                url=item.get("url") or "",
                content=item.get("content") or "",
            )
            for item in response.get("results", [])
            if item.get("content")
        ]

    return search
