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
