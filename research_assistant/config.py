import getpass
import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
DEFAULT_MODEL = "nvidia/nemotron-3-ultra-550b-a55b:free"
FREE_SUFFIX = ":free"
REQUIRED_KEYS = ("OPENROUTER_API_KEY", "TAVILY_API_KEY")


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    openrouter_api_key: str = field(repr=False)
    tavily_api_key: str = field(repr=False)
    model: str = DEFAULT_MODEL
    author_name: str = ""
    github_url: str = ""
    linkedin_url: str = ""


def read_environment() -> dict[str, str]:
    from_file = dotenv_values(ENV_FILE)
    return {
        **{name: value for name, value in from_file.items() if value},
        **{name: value for name, value in os.environ.items() if value},
    }
