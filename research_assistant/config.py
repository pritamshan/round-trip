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


def prompt_for_search_key() -> None:
    if read_environment().get("TAVILY_API_KEY", "").strip():
        return
    if sys.stdin is None or not sys.stdin.isatty():
        return
    try:
        entered = getpass.getpass("Enter your Tavily API key (input is hidden): ")
    except (EOFError, OSError):
        return
    if entered.strip():
        os.environ["TAVILY_API_KEY"] = entered.strip()


def _link(environ: Mapping[str, str], name: str) -> str:
    value = environ.get(name, "").strip()
    return value if value.startswith("https://") else ""


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    if environ is None:
        environ = read_environment()
    values = {name: environ.get(name, "").strip() for name in REQUIRED_KEYS}
    missing = [name for name, value in values.items() if not value]
    if missing:
        raise ConfigError(
            f"Missing {' and '.join(missing)}. Add the values to a .env file "
            "in the project folder, then reload this page."
        )
    model = environ.get("OPENROUTER_MODEL", "").strip() or DEFAULT_MODEL
    if not model.endswith(FREE_SUFFIX):
        raise ConfigError(
            f"OPENROUTER_MODEL is set to '{model}'. Only free models, whose "
            f"IDs end in '{FREE_SUFFIX}', are allowed."
        )
    return Settings(
        openrouter_api_key=values["OPENROUTER_API_KEY"],
        tavily_api_key=values["TAVILY_API_KEY"],
        model=model,
        author_name=environ.get("AUTHOR_NAME", "").strip(),
        github_url=_link(environ, "GITHUB_URL"),
        linkedin_url=_link(environ, "LINKEDIN_URL"),
    )
