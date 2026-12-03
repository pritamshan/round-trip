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


def render_step(step: int, node: str, update: dict) -> None:
    st.subheader(f"{step}. {node.capitalize()}", anchor=False)
    label = step_label(node, update)
    if label:
        st.markdown(f":{STEP_COLOURS.get(label, 'blue')}[**{label}**]")

    if node == "supervisor":
        upcoming = update["next_step"]
        name = "Finish" if upcoming == "end" else upcoming.capitalize()
        st.markdown(f"**Next: {name}.** {update['task']}")
    elif node == "researcher" and not update.get("unsourced"):
        preview("research", update["findings"][-1], RESEARCH_PREVIEW, step)
    elif node == "writer":
        st.caption(f"{len(update['draft']):,} characters")
        preview("draft", update["draft"], DRAFT_PREVIEW, step)
    elif node == "critiquer":
        preview("review", update["feedback"], REVIEW_PREVIEW, step)

    for warning in update.get("warnings", []):
        st.warning(warning)
    st.divider()


def render_log(steps: list) -> None:
    with scroll_area("log"):
        for number, (node, update) in enumerate(steps, 1):
            render_step(number, node, update)


def next_agent(node: str, update: dict) -> str | None:
    if node == "supervisor":
        return None if update["next_step"] == "end" else update["next_step"]
    return "critiquer" if node == "writer" else "supervisor"


def render_reviews(slot, steps: list) -> None:
    reviews = []
    draft = 0
    for step, (node, update) in enumerate(steps, 1):
        if node == "writer":
            draft = update["drafts_written"]
        elif node == "critiquer":
            reviews.append((step, draft, update))
    if not reviews:
        slot.empty()
        return
    outcomes = {
        "approved": ("green", "approved"),
        "revise": ("red", "sent back"),
        "unreviewed": ("orange", "not reviewed"),
    }
    with slot.container():
        st.subheader("Reviewer's notes", anchor=False)
        for step, number, update in reviews:
            colour, outcome = outcomes[update["verdict"]]
            st.markdown(f":{colour}[**Draft {number} {outcome}**] at step {step}")
            note = re.sub(
                r"^\W*verdict\s*:.*$",
                "",
                update["feedback"],
                flags=re.MULTILINE | re.IGNORECASE,
            )
            if note.strip():
                st.text(excerpt(note, NOTE_PREVIEW))


def render_idle(slot) -> None:
    with slot.container():
        st.header("Your report appears here", anchor=False)
        st.markdown(
            "Enter a topic and four agents will research it, write a report, "
            "review it and revise it."
        )
        st.markdown(
            f"The loop repeats until a draft is approved or {MAX_DRAFTS} drafts "
            "are written. The critiquer reviews against five quality criteria."
        )
