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


def render(steps, pending: str | None = None, example: bool = False) -> str:
    rows = events(EXAMPLE_STEPS if example else steps)
    if pending:
        rows.append(
            {
                "node": pending,
                "label": "Working",
                "tone": "pending",
                "returning": bool(steps)
                and steps[-1][0] != "writer"
                and _is_returning(steps),
                "warned": False,
            }
        )
    items = []
    previous = None
    for number, row in enumerate(rows, 1):
        row["motion"] = ""
        if not example and number == len(rows):
            row["motion"] = "is-new"
        elif pending and number == len(rows) - 1:
            row["motion"] = "is-arrived"
        items.append(_row(number, row, previous))
        previous = row["node"]
    heads = "".join(
        f'<div class="lane-head{" is-active" if agent == pending else ""}">'
        f"<strong>{agent.capitalize()}</strong><span>{escape(ROLES[agent])}</span></div>"
        for agent in AGENTS
    )
    lines = "".join(
        f'<i class="lifeline" style="left:{_center(agent)}%"></i>' for agent in AGENTS
    )
    caption = (
        '<p class="lanes-caption">Example route, not a real run. '
        "Your run draws its own.</p>"
        if example
        else ""
    )
    return (
        f'<div class="lanes{" is-example" if example else ""}">{caption}'
        f'<div class="lane-heads">{heads}</div>'
        f'<div class="lane-body" style="height:{max(len(rows), 1) * ROW_HEIGHT}px">'
        f'<div class="lane-lines" aria-hidden="true">{lines}</div>'
        f'<ol aria-label="Handoffs between agents">{"".join(items)}</ol></div></div>'
    )


def _is_returning(steps) -> bool:
    for node, update in reversed(steps):
        if node == "critiquer":
            return update["verdict"] == "revise"
    return False
