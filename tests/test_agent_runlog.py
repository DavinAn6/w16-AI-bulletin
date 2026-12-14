"""Agent run log + step recorder."""

import json

import pytest

import config
from agent import runlog


@pytest.fixture(autouse=True)
def isolated_log(monkeypatch, tmp_path):
    runlog.clear()
    monkeypatch.setattr(config, "AGENT_LOG_PATH", str(tmp_path / "agent_runs.jsonl"))
    monkeypatch.setattr(config, "AGENT_LOG_MAX_BYTES", 0)
    yield
    runlog.clear()


def test_write_appends_jsonl_and_recent(tmp_path):
    runlog.write({"trace_id": "run-1", "status": "answer"})
    runlog.write({"trace_id": "run-2", "status": "partial"})

    lines = (tmp_path / "agent_runs.jsonl").read_text(encoding="utf-8").splitlines()
    entries = [json.loads(line) for line in lines]

    assert [entry["trace_id"] for entry in entries] == ["run-1", "run-2"]
    assert entries[0]["at"]
    assert [entry["trace_id"] for entry in runlog.recent()] == ["run-2", "run-1"]
    assert [entry["trace_id"] for entry in runlog.recent(trace_id="run-1")] == [
        "run-1"
    ]


def test_empty_path_keeps_memory_only(monkeypatch):
    monkeypatch.setattr(config, "AGENT_LOG_PATH", "")

    runlog.write({"trace_id": "run-1", "status": "answer"})

    assert runlog.recent()[0]["trace_id"] == "run-1"


def test_step_recorder_redacts_arguments():
    recorder = runlog.StepRecorder()

    recorder.record(
        step=1,
        tool="search_posts",
        arguments={"query": "secret query"},
        response={"ok": True, "tool": "search_posts", "result": {"count": 1}},
        duration_ms=3.4,
        model="default",
    )

    entry = recorder.entries[0]
    assert entry["tool"] == "search_posts"
    assert entry["args_summary"]["query_len"] == 12
    assert entry["args_summary"]["query_hash"]
    assert "secret query" not in json.dumps(entry, ensure_ascii=False)
    assert entry["ok"] is True
    assert entry["duration_ms"] == 3.4
    assert entry["model"] == "default"


def test_run_log_rotates(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "AGENT_LOG_MAX_BYTES", 120)
    monkeypatch.setattr(config, "AGENT_LOG_BACKUP_COUNT", 1)

    runlog.write({"trace_id": "run-1", "padding": "x" * 80})
    runlog.write({"trace_id": "run-2", "padding": "y" * 80})

    assert (tmp_path / "agent_runs.jsonl.1").exists()
    current = (tmp_path / "agent_runs.jsonl").read_text(encoding="utf-8")
    assert '"trace_id": "run-2"' in current
