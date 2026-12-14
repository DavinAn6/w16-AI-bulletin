"""writing_check workflow."""

import pytest

from agent.workflows import run_writing_check


def test_writing_check_success():
    calls = []

    def executor(name, args, **kwargs):
        calls.append((name, args))
        result = {
            "detect_duplicate": {
                "level": "similar",
                "max_score": 0.75,
                "candidates": [],
            },
            "suggest_title": {"titles": ["제목 후보"]},
            "suggest_tags": {"tags": ["rag"]},
        }[name]
        return {"ok": True, "tool": name, "result": result}

    result = run_writing_check(
        {"title": "t", "body": "b"},
        executor=executor,
        trace_id="run-1",
    )

    assert [name for name, _ in calls] == [
        "detect_duplicate",
        "suggest_title",
        "suggest_tags",
    ]
    assert result["status"] == "answer"
    assert result["route"] == "workflow"
    assert result["workflow"] == "writing_check"
    assert result["result"]["duplicate"]["level"] == "similar"
    assert result["result"]["titles"] == ["제목 후보"]
    assert result["result"]["tags"] == ["rag"]
    assert result["tools_used"] == [
        "detect_duplicate",
        "suggest_title",
        "suggest_tags",
    ]
    assert result["tools_failed"] == []
    assert result["steps"] == 3
    assert result["trace_id"] == "run-1"


def test_writing_check_partial_failure():
    def executor(name, args, **kwargs):
        if name == "suggest_tags":
            return {
                "ok": False,
                "tool": name,
                "error": {"code": "LLM_BAD_OUTPUT", "message": "bad"},
            }
        return {
            "ok": True,
            "tool": name,
            "result": {"titles": ["t"], "tags": []}
            if name == "suggest_title"
            else {"level": "none", "candidates": []},
        }

    result = run_writing_check(
        {"title": "t", "body": "b"},
        executor=executor,
        trace_id="run-2",
    )

    assert result["status"] == "partial"
    assert result["stop_reason"] == "tool_error"
    assert result["can_continue"] is True
    assert result["result"]["titles"] == ["t"]
    assert result["tools_failed"] == [
        {"tool": "suggest_tags", "code": "LLM_BAD_OUTPUT", "message": "bad"}
    ]


def test_writing_check_all_fail():
    def executor(name, args, **kwargs):
        return {
            "ok": False,
            "tool": name,
            "error": {"code": "TOOL_FAILED", "message": "down"},
        }

    result = run_writing_check(
        {"title": "t", "body": "b"},
        executor=executor,
        trace_id="run-3",
    )

    assert result["status"] == "error"
    assert result["stop_reason"] == "tool_error"
    assert result["tools_used"] == []
    assert len(result["tools_failed"]) == 3


def test_writing_check_requires_title_and_body():
    with pytest.raises(ValueError):
        run_writing_check({"title": "", "body": "b"}, executor=lambda *_: {})

    with pytest.raises(ValueError):
        run_writing_check({"title": "t", "body": ""}, executor=lambda *_: {})


def test_writing_check_rejects_non_string_draft():
    with pytest.raises(ValueError):
        run_writing_check({"title": 1, "body": "b"}, executor=lambda *_: {})


def test_writing_check_records_steps():
    from agent.runlog import StepRecorder

    recorder = StepRecorder()

    run_writing_check(
        {"title": "t", "body": "b"},
        executor=lambda name, args, **kwargs: {
            "ok": True,
            "tool": name,
            "result": {},
        },
        trace_id="run-4",
        recorder=recorder,
    )

    assert [entry["tool"] for entry in recorder.entries] == [
        "detect_duplicate",
        "suggest_title",
        "suggest_tags",
    ]
    assert [entry["step"] for entry in recorder.entries] == [1, 2, 3]
