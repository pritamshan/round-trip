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


def render_live(slot, steps: list, working: str, max_steps: int) -> None:
    draft, drafts, findings = "", 0, ""
    for node, update in steps:
        if node == "writer":
            draft, drafts = update["draft"], update["drafts_written"]
        elif node == "researcher" and not update.get("unsourced"):
            findings = update["findings"][-1]
    if draft:
        showing = f" Showing draft {drafts}."
    elif findings:
        showing = " Showing the research notes."
    else:
        showing = ""
    with slot.container():
        st.info(
            f"**{working.capitalize()}** is working. "
            f"{len(steps)} of at most {max_steps} steps done.{showing}",
            icon="spinner",
        )
        latest, log = st.tabs(["Latest", "Step log"])
        with latest:
            with scroll_area("sheet"):
                if draft:
                    st.markdown(draft)
                elif findings:
                    st.markdown(findings)
                else:
                    st.caption("The first material appears here.")
        with log:
            render_log(steps)


def headline(state: dict) -> tuple[str, str]:
    if not state["draft"]:
        return "No report", "red"
    draft = f"Draft {state['drafts_written']}"
    if state["outcome"] != "approved":
        return f"{draft}: not approved", "orange"
    if state["unsourced"]:
        return f"{draft}: approved, no sources", "orange"
    return f"{draft}: approved", "green"


def download_report(topic: str, draft: str) -> None:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", topic).strip("_")[:80] or "topic"
    st.download_button(
        "Download report",
        data=draft,
        file_name=f"research_report_{slug}.txt",
        mime="text/plain",
        icon=":material/download:",
        on_click="ignore",
    )


def render_verdict_sentence(state: dict) -> None:
    if not state["draft"]:
        st.error("No report was generated.")
    elif state["outcome"] == "approved" and state["unsourced"]:
        st.warning("The reviewer approved the writing, but check every claim.")
    elif state["outcome"] == "approved":
        st.success("Research complete. The reviewer approved this report.")
    elif state["outcome"] == "limit_reached":
        st.warning(
            f"Research finished at the limit of {MAX_DRAFTS} drafts. "
            "This report was not approved."
        )
    else:
        st.warning("The run did not finish. This is the latest unapproved draft.")


def render_outcome(topic: str, result: workflow.RunResult) -> None:
    state = result.state
    if result.error:
        st.error(result.error, icon=":material/error:")
        if result.details:
            with st.expander("Technical details"):
                st.code(
                    clients.redact(
                        result.details,
                        settings.openrouter_api_key,
                        settings.tavily_api_key,
                    ),
                    language="text",
                )
    title, colour = headline(state)
    with st.container(key="verdict"):
        with st.container(horizontal=True, vertical_alignment="top"):
            with st.container(key="verdict-text"):
                st.header(f":{colour}[{title}]", anchor=False)
                render_verdict_sentence(state)
            if state["draft"]:
                download_report(topic, state["draft"])
    if not state["draft"]:
        return
    if state["unsourced"]:
        st.warning(
            "No web research was retrieved. This report is not backed by sources.",
            icon=":material/warning:",
        )
    for warning in state["warnings"]:
        st.warning(warning)


def render_findings(state: dict) -> None:
    with scroll_area("notes"):
        if state["unsourced"] or not state["findings"]:
            st.caption("No web research was retrieved.")
            return
        for number, finding in enumerate(state["findings"], 1):
            st.markdown(f"**Finding {number}**")
            st.markdown(finding)


def render_report(slot, topic: str, result: workflow.RunResult) -> None:
    state = result.state
    draft = state["draft"]
    with slot.container():
        render_outcome(topic, result)
        if not draft:
            st.caption(f"Topic: {topic}")
            log, notes = st.tabs(["Step log", "Research notes"])
            with log:
                render_log(result.steps)
            with notes:
                render_findings(state)
            with st.expander("Final workflow state"):
                st.json(dict(state))
            return

        with st.container(horizontal=True, key="stats"):
            st.metric("Drafts written", state["drafts_written"], width="content")
            st.metric(
                "Research entries",
                0 if state["unsourced"] else len(state["findings"]),
                width="content",
            )
            st.metric("Words", f"{len(draft.split()):,}", width="content")
            st.metric("Characters", f"{len(draft):,}", width="content")
            st.caption(f"Topic: {topic}")

        report, log, notes = st.tabs(["Report", "Step log", "Research notes"])
        with report:
            with scroll_area("sheet"):
                st.markdown(draft)
        with log:
            render_log(result.steps)
        with notes:
            render_findings(state)


st.set_page_config(
    page_title="Round Trip", page_icon=str(FAVICON), layout="wide"
)
st.html(STYLES)

prompt_for_search_key()
try:
    settings = load_settings()
except ConfigError as problem:
    st.title("Round Trip", anchor=False)
    st.error(str(problem))
    st.stop()

with st.container(key="bar", horizontal=True, vertical_alignment="bottom"):
    st.title("Round Trip", anchor=False, width="content")
    with st.form("research", border=False):
        with st.container(horizontal=True, vertical_alignment="bottom"):
            topic = st.text_input(
                "Research topic",
                placeholder="e.g. How attention works in Transformer models",
                max_chars=MAX_TOPIC_CHARS,
            ).strip()
            start = st.form_submit_button("Start research", type="primary")
    with st.popover("Run settings", width="content"):
        max_steps = st.slider(
            "Maximum workflow steps",
            min_value=workflow.MIN_STEPS,
            max_value=workflow.MAX_STEPS,
            value=workflow.DEFAULT_STEPS,
            help="Each agent turn is one step. A full three-draft run needs 12.",
        )
        st.caption(f"Model: {settings.model}")
        st.success("API keys loaded.", icon=":material/key:")

with st.container(key="meta"):
    st.caption(f"{STACK} · {settings.model} · up to {max_steps} steps")
message = st.empty()

route_column, report_column = st.columns([57, 43], gap="medium")
with route_column:
    route = st.empty()
    with st.container(key="reviews"):
        reviews = st.empty()
with report_column:
    with st.container(key="pane"):
        pane = st.empty()

if start:
    st.session_state.pop("run", None)
    if not topic:
        message.error("Enter a research topic.")
    else:
        steps: list = []

        def show_progress() -> None:
            working = next_agent(*steps[-1]) if steps else "supervisor"
            route.html(lanes.render(steps, pending=working))
            render_reviews(reviews, steps)
            if working:
                render_live(pane, steps, working, max_steps)

        def show_step(step: int, node: str, update: dict) -> None:
            steps.append((node, update))
            show_progress()
            time.sleep(STEP_PAUSE_SECONDS)

        graph = workflow.build_graph(
            clients.build_llm(settings), clients.build_search(settings)
        )
        show_progress()
        result = workflow.run_research(graph, topic, max_steps, show_step)
        st.session_state["run"] = (topic, result)

if "run" in st.session_state:
    saved_topic, saved = st.session_state["run"]
    route.html(lanes.render(saved.steps))
    render_reviews(reviews, saved.steps)
    render_report(pane, saved_topic, saved)
else:
    route.html(lanes.render([], example=True))
    reviews.empty()
    render_idle(pane)
