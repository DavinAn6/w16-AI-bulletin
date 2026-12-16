"""Agent eval failure classification."""

from scripts.eval_agent import classify_failures


def test_classify_failures_maps_check_names():
    assert classify_failures({"tools": True, "status": True}) == []

    failures = classify_failures(
        {
            "tools": False,
            "status": False,
            "sources": False,
            "evidence": False,
        }
    )
    assert failures == [
        "tool_selection",
        "status_mismatch",
        "missing_sources",
        "missing_evidence",
    ]


def test_classify_failures_handles_exception():
    assert classify_failures(error=True) == ["exception"]
