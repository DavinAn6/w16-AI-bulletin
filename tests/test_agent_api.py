"""POST /api/agent/run."""

import agent.workflows


def test_agent_writing_check_requires_draft(client):
    res = client.post("/api/agent/run", json={"intent": "writing_check"})

    assert res.status_code == 400
    assert "draft" in res.get_json()["error"]


def test_agent_writing_check_returns_envelope(client, monkeypatch):
    canned = {
        "trace_id": "run-1",
        "status": "answer",
        "route": "workflow",
        "workflow": "writing_check",
        "result": {
            "duplicate": {"level": "none", "candidates": []},
            "titles": ["t"],
            "tags": ["rag"],
        },
        "tools_used": ["detect_duplicate", "suggest_title", "suggest_tags"],
        "tools_failed": [],
        "stop_reason": "final",
        "can_continue": False,
        "steps": 3,
        "elapsed_ms": 1,
        "error": None,
    }
    monkeypatch.setattr(
        agent.workflows,
        "run_writing_check",
        lambda draft, trace_id=None: canned,
    )

    res = client.post(
        "/api/agent/run",
        json={
            "intent": "writing_check",
            "draft": {"title": "t", "body": "b"},
        },
    )

    assert res.status_code == 200
    assert res.get_json() == canned


def test_agent_auto_requires_question(client):
    res = client.post("/api/agent/run", json={"intent": "auto"})

    assert res.status_code == 400
    assert "question" in res.get_json()["error"]


def test_agent_rejects_non_string_intent(client):
    res = client.post("/api/agent/run", json={"intent": 1, "question": "q"})

    assert res.status_code == 400
    assert "intent" in res.get_json()["error"]


def test_agent_auto_rejects_non_string_question(client):
    res = client.post("/api/agent/run", json={"intent": "auto", "question": 1})

    assert res.status_code == 400
    assert "question" in res.get_json()["error"]
