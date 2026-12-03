from research_assistant import lanes

SENT_BACK = [
    ("supervisor", {"next_step": "writer"}),
    ("writer", {"drafts_written": 1}),
    ("critiquer", {"verdict": "revise"}),
    ("supervisor", {"next_step": "writer"}),
    ("writer", {"drafts_written": 2}),
    ("critiquer", {"verdict": "approved"}),
]


def test_only_the_send_back_route_is_marked_as_returning():
    rows = lanes.events(SENT_BACK)
    assert [row["returning"] for row in rows] == [
        False,
        False,
        False,
        True,
        True,
        False,
    ]
    assert rows[3]["label"] == "Back to Writer"


def test_verdicts_are_labelled_without_overstating_them():
    assert lanes.events(SENT_BACK)[2]["label"] == "Sent back"
    unreviewed = lanes.events([("critiquer", {"verdict": "unreviewed"})])[0]
    assert (unreviewed["label"], unreviewed["tone"]) == ("Not reviewed", "caution")
    limit = ("supervisor", {"next_step": "end", "outcome": "limit_reached"})
    assert lanes.events([limit])[0]["tone"] == "caution"


def test_missing_research_is_not_drawn_as_gathered():
    drawn = lanes.render([("researcher", {"unsourced": True})])
    assert "No web research" in drawn
    assert "Notes gathered" not in drawn


def test_only_the_newest_handoff_is_drawn():
    running = lanes.render(SENT_BACK[:3], pending="supervisor")
    assert running.count("is-new") == 1 and running.count("is-arrived") == 1
    assert lanes.render(SENT_BACK).count("is-new") == 1
    assert "is-new" not in lanes.render([], example=True)


def test_pending_agent_and_example_are_identified():
    assert "tone-pending" in lanes.render(SENT_BACK[:3], pending="supervisor")
    assert "tone-pending" not in lanes.render(SENT_BACK)
    assert "not a real run" in lanes.render([], example=True)
    assert "not a real run" not in lanes.render(SENT_BACK)
