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
