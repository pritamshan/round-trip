from html import escape

from research_assistant.state import MAX_DRAFTS

AGENTS = ("supervisor", "researcher", "writer", "critiquer")
ROLES = {
    "supervisor": "Routes by fixed rules",
    "researcher": "Searches and summarises",
    "writer": "Drafts and revises",
    "critiquer": f"Reviews the first {MAX_DRAFTS - 1} drafts",
}
VERDICTS = {
    "approved": ("Approved", "approved"),
    "revise": ("Sent back", "returned"),
    "unreviewed": ("Not reviewed", "caution"),
}
ROW_HEIGHT = 38
HALF_BOX = 11.5
EXAMPLE_STEPS = (
    ("supervisor", {"next_step": "researcher"}),
    ("researcher", {}),
    ("supervisor", {"next_step": "writer"}),
    ("writer", {"drafts_written": 1}),
    ("critiquer", {"verdict": "revise"}),
    ("supervisor", {"next_step": "writer"}),
    ("writer", {"drafts_written": 2}),
    ("critiquer", {"verdict": "approved"}),
    ("supervisor", {"next_step": "end", "outcome": "approved"}),
)


def events(steps) -> list[dict]:
    rows = []
    returning = False
    for node, update in steps:
        tone = "plain"
        if node == "supervisor":
            upcoming = update["next_step"]
            if upcoming == "end":
                label = "Finish"
                tone = (
                    "approved" if update.get("outcome") == "approved" else "caution"
                )
            elif returning:
                label = f"Back to {upcoming.capitalize()}"
            else:
                label = f"To {upcoming.capitalize()}"
        elif node == "researcher":
            if update.get("unsourced"):
                label, tone = "No web research", "caution"
            else:
                label = "Notes gathered"
        elif node == "writer":
            label = f"Draft {update['drafts_written']}"
            tone = "draft"
        else:
            label, tone = VERDICTS[update["verdict"]]
        rows.append(
            {
                "node": node,
                "label": label,
                "tone": tone,
                "returning": returning and node != "critiquer",
                "warned": bool(update.get("warnings")),
            }
        )
        if node == "critiquer":
            returning = update["verdict"] == "revise"
        elif node == "writer":
            returning = False
    return rows


def _center(node: str) -> float:
    return AGENTS.index(node) * 25 + 12.5


def _connector(previous: str, node: str) -> str:
    start, end = _center(previous), _center(node)
    direction = "right" if end > start else "left"
    edge = end - HALF_BOX if direction == "right" else end + HALF_BOX
    left, width = min(start, edge), abs(edge - start)
    return (
        f'<i class="drop" style="left:{start}%"></i>'
        f'<i class="across to-{direction}" style="left:{left}%;width:{width}%"></i>'
        f'<i class="tip {direction}" style="left:{edge}%"></i>'
    )


def _row(number: int, row: dict, previous: str | None) -> str:
    node = row["node"]
    classes = ["lane-row", f"tone-{row['tone']}"]
    if row["returning"]:
        classes.append("is-return")
    if row["motion"]:
        classes.append(row["motion"])
    name = f"Step {number}: {node.capitalize()}, {row['label']}"
    if row["warned"]:
        classes.append("has-warning")
        name += ", with a warning"
    return (
        f'<li class="{" ".join(classes)}" style="top:{(number - 1) * ROW_HEIGHT}px" '
        f'aria-label="{escape(name)}">'
        f'<span class="lane-number" aria-hidden="true">{number}</span>'
        '<span class="lane-track" aria-hidden="true">'
        f"{_connector(previous, node) if previous else ''}"
        f'<span class="event" style="left:{_center(node)}%">{escape(row["label"])}'
        "</span></span></li>"
    )
