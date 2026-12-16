"""writing_check workflow."""

import pytest

from agent.workflows import run_post_summary, run_writing_check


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


def search_response(results):
    return {
        "ok": True,
        "tool": "search_posts",
        "result": {"mode": "search", "count": len(results), "results": results},
    }


def summary_response(post_id="p1", title="RAG 글", summary="요약 결과"):
    return {
        "ok": True,
        "tool": "summarize_thread",
        "result": {
            "post_id": post_id,
            "title": title,
            "scope": "all",
            "summary": summary,
        },
    }


def candidate(post_id, title, score):
    return {
        "post_id": post_id,
        "title": title,
        "score": score,
        "source_type": "post",
        "snippet": "내용",
        "comment_count": 3,
    }


def test_post_summary_needs_choice_for_close_candidates():
    calls = []

    def executor(name, args, **kwargs):
        calls.append((name, args))
        return search_response(
            [
                candidate("p1", "RAG 글", 0.80),
                candidate("p2", "RAG 평가", 0.79),
            ]
        )

    result = run_post_summary("RAG 글 요약해줘", executor=executor)

    assert [name for name, _ in calls] == ["search_posts"]
    assert result["status"] == "partial"
    assert result["stop_reason"] == "needs_choice"
    assert result["can_continue"] is True
    assert result["result"]["needs_choice"] is True
    assert [item["post_id"] for item in result["result"]["candidates"]] == [
        "p1",
        "p2",
    ]
    assert result["result"]["candidates"][0]["comment_count"] == 3
    assert result["tools_used"] == ["search_posts"]


def test_post_summary_auto_summarizes_clear_top():
    calls = []

    def executor(name, args, **kwargs):
        calls.append((name, args))
        if name == "search_posts":
            return search_response(
                [
                    candidate("p1", "RAG 글", 0.90),
                    candidate("p2", "RAG 평가", 0.70),
                ]
            )
        return summary_response()

    result = run_post_summary("RAG 글 요약해줘", executor=executor)

    assert calls[1] == (
        "summarize_thread",
        {"post_id": "p1", "scope": "all"},
    )
    assert result["status"] == "answer"
    assert result["result"]["answer"] == "요약 결과"
    assert result["result"]["sources"][0]["post_id"] == "p1"
    assert result["tools_used"] == ["search_posts", "summarize_thread"]
    assert result["steps"] == 2


def test_post_summary_with_post_id_skips_search():
    calls = []

    def executor(name, args, **kwargs):
        calls.append((name, args))
        return summary_response(summary="댓글 요약")

    result = run_post_summary(
        "RAG 글 댓글 요약해줘",
        post_id="p1",
        executor=executor,
    )

    assert calls == [("summarize_thread", {"post_id": "p1", "scope": "comments"})]
    assert result["status"] == "answer"
    assert result["result"]["answer"] == "댓글 요약"
    assert result["steps"] == 1


def test_post_summary_without_matches_is_insufficient():
    def executor(name, args, **kwargs):
        return search_response([candidate("p1", "약한 후보", 0.30)])

    result = run_post_summary("없는 글 요약해줘", executor=executor)

    assert result["status"] == "insufficient"
    assert "요약할 글을 찾지 못했습니다" in result["result"]["answer"]
    assert result["result"]["max_score"] == 0.30
    assert result["result"]["related"][0]["post_id"] == "p1"
    assert result["tools_used"] == ["search_posts"]


def test_post_summary_partial_when_summary_fails():
    def executor(name, args, **kwargs):
        if name == "search_posts":
            return search_response([candidate("p1", "RAG 글", 0.90)])
        return {
            "ok": False,
            "tool": name,
            "error": {"code": "LLM_BAD_OUTPUT", "message": "bad"},
        }

    result = run_post_summary("RAG 글 요약해줘", executor=executor)

    assert result["status"] == "partial"
    assert result["stop_reason"] == "tool_error"
    assert result["can_continue"] is True
    assert result["tools_failed"] == [
        {"tool": "summarize_thread", "code": "LLM_BAD_OUTPUT", "message": "bad"}
    ]
    assert result["result"]["candidates"][0]["post_id"] == "p1"
