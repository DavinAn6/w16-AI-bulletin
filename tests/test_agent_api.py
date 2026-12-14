"""Agent API."""

import pytest

import agent.runlog
import agent.workflows
import config


@pytest.fixture(autouse=True)
def clean_runlog():
    agent.runlog.clear()
    yield
    agent.runlog.clear()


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
        lambda draft, trace_id=None, recorder=None: canned,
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
    run = agent.runlog.recent()[0]
    assert run["route"] == "workflow"
    assert run["status"] == "answer"
    assert run["steps"] == 3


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


def test_agent_runs_returns_recent(client, monkeypatch):
    monkeypatch.setattr(config, "AGENT_LOG_PATH", "")
    agent.runlog.write({"trace_id": "run-1", "status": "answer"})
    agent.runlog.write({"trace_id": "run-2", "status": "partial"})

    res = client.get("/api/agent/runs")

    assert res.status_code == 200
    assert [run["trace_id"] for run in res.get_json()["runs"]] == [
        "run-2",
        "run-1",
    ]


def test_agent_runs_filters_trace_id(client, monkeypatch):
    monkeypatch.setattr(config, "AGENT_LOG_PATH", "")
    agent.runlog.write({"trace_id": "run-1", "status": "answer"})
    agent.runlog.write({"trace_id": "run-2", "status": "partial"})

    res = client.get("/api/agent/runs?trace_id=run-1")

    assert [run["trace_id"] for run in res.get_json()["runs"]] == ["run-1"]


def test_agent_runs_limit(client, monkeypatch):
    monkeypatch.setattr(config, "AGENT_LOG_PATH", "")
    for index in range(3):
        agent.runlog.write({"trace_id": f"run-{index}", "status": "answer"})

    res = client.get("/api/agent/runs?limit=1")

    assert [run["trace_id"] for run in res.get_json()["runs"]] == ["run-2"]
