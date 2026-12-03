import itertools
import re
import time
from pathlib import Path

import streamlit as st

from research_assistant import clients, lanes, workflow
from research_assistant.config import (
    ConfigError,
    load_settings,
    prompt_for_search_key,
)
from research_assistant.state import MAX_DRAFTS

ROOT = Path(__file__).resolve().parent
STYLES = ROOT / "research_assistant" / "styles.css"
FAVICON = ROOT / "static" / "favicon.svg"
RESEARCH_PREVIEW = 300
DRAFT_PREVIEW = 400
REVIEW_PREVIEW = 300
NOTE_PREVIEW = 260
SCROLL_HEIGHT = 520
MAX_TOPIC_CHARS = 300
STEP_PAUSE_SECONDS = 0.3
STEP_COLOURS = {
    "No web research": "orange",
    "Research gathered": "green",
    "Draft approved": "green",
    "Revisions requested": "red",
    "Draft not reviewed": "orange",
}
VERDICT_BADGES = {
    "approved": "Draft approved",
    "revise": "Revisions requested",
    "unreviewed": "Draft not reviewed",
}
STACK = "LangGraph · OpenRouter · Tavily · Streamlit"


redraws = itertools.count()


def scroll_area(name: str):
    return st.container(
        height=SCROLL_HEIGHT, border=False, key=f"{name}-{next(redraws)}"
    )


def excerpt(text: str, limit: int) -> str:
    plain = re.sub(r"^\s*#{1,6}\s.*$", "", text, flags=re.MULTILINE)
    plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", plain)
    plain = re.sub(r"\(?https?://\S+", "", plain)
    plain = re.sub(r"^\s*[-*+]\s+", "• ", plain, flags=re.MULTILINE)
    plain = re.sub(r"\*\*|`", "", plain)
    lines = (" ".join(line.split()) for line in plain.splitlines())
    plain = "\n".join(line for line in lines if line)
    if len(plain) <= limit:
        return plain
    return plain[:limit].rsplit(" ", 1)[0] + "…"


def preview(label: str, text: str, limit: int, step: int) -> None:
    if len(text) <= limit:
        st.markdown(re.sub(r"(?<!\n)\n(?!\n)", "  \n", text))
        return
    st.text(excerpt(text, limit))
    with st.expander(f"Full {label} (step {step})"):
        st.markdown(text)


def step_label(node: str, update: dict) -> str:
    if node == "researcher":
        return "No web research" if update.get("unsourced") else "Research gathered"
    if node == "writer":
        return f"Draft {update['drafts_written']} written"
    if node == "critiquer":
        return VERDICT_BADGES[update["verdict"]]
    return ""
