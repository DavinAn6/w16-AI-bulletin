"""Agent loop skeleton with fake selector/executor."""

import json

import config
from agent.loop import AgentLoop
from agent.types import RouteDecision, Selection, ToolCall


class FakeSelector:
    def __init__(self, selections, final=None):
        self.selections = list(selections)
        self.final_selection = final or Selection(final="final")
        self.calls = []
        self.finalize_calls = []

    def select(self, messages, tools, model):
        self.calls.append(list(messages))
        return self.selections.pop(0)

    def finalize(self, messages, model):
        self.finalize_calls.append(list(messages))
        return self.final_selection


def run_loop(
    selector,
    executor,
    *,
    decision=None,
    max_steps=5,
    run_logger=None,
    workflow_runner=None,
):
    router = type(
        "FakeRouter",
        (),
        {"route": lambda self, request: decision or RouteDecision(max_steps=max_steps)},
    )()
    loop = AgentLoop(
        router=router,
        selector=selector,
        executor=executor,
        tools=[],
        max_steps=max_steps,
        run_logger=run_logger or (lambda entry: None),
        workflow_runner=workflow_runner,
    )
    return loop.run({"question": "q"}, trace_id="run-1")


def test_loop_rejects_unevidenced_final_without_tool():
    selector = FakeSelector([Selection(final="일반 상식 답")])
    called = []

    result = run_loop(
        selector, lambda name, args, **kwargs: called.append((name, args))
    )

    assert result["status"] == "insufficient"
    assert "근거를 찾지 못했습니다" in result["result"]["answer"]
    assert result["result"]["answer"] != "일반 상식 답"
    assert result["steps"] == 1
    assert result["tools_used"] == []
    assert result["stop_reason"] == "final"
    assert called == []


def test_loop_executes_tool_and_continues():
    selector = FakeSelector(
        [
            Selection(tool_calls=[ToolCall("search_posts", {"query": "x"}, id="t1")]),
            Selection(final="완료"),
        ]
    )
    calls = []

    def executor(name, args, **kwargs):
        calls.append((name, args))
        return {
            "ok": True,
            "tool": name,
            "result": {
                "mode": "search",
                "count": 1,
                "results": [
                    {
                        "post_id": "p1",
                        "title": "RAG 글",
                        "score": 0.82,
                        "source_type": "post",
                        "snippet": "내용",
                    }
                ],
            },
        }

    result = run_loop(selector, executor)

    assert calls == [("search_posts", {"query": "x"})]
    assert result["status"] == "answer"
    assert result["result"]["answer"] == "완료"
    assert result["result"]["sources"][0]["post_id"] == "p1"
    assert result["result"]["max_score"] == 0.82
    assert result["tools_used"] == ["search_posts"]
    assert result["steps"] == 2
    assert any(
        message.get("role") == "tool" and message.get("tool_call_id") == "t1"
        for message in selector.calls[1]
    )


def test_loop_finalizes_at_max_steps():
    selector = FakeSelector(
        [
            Selection(tool_calls=[ToolCall("search_posts", {"query": "x"})]),
            Selection(tool_calls=[ToolCall("search_posts", {"query": "y"})]),
        ],
        final=Selection(final="마지막 답"),
    )

    result = run_loop(
        selector,
        lambda name, args, **kwargs: {"ok": True, "tool": name, "result": {}},
        max_steps=2,
    )

    assert result["steps"] == 2
    assert result["stop_reason"] == "max_steps"
    assert result["status"] == "partial"
    assert result["can_continue"] is True
    assert result["result"]["answer"] == "마지막 답"
    assert len(selector.finalize_calls) == 1


def test_loop_records_tool_failure():
    selector = FakeSelector(
        [
            Selection(tool_calls=[ToolCall("get_post", {"post_id": "missing"})]),
            Selection(final="일부 결과"),
        ]
    )

    result = run_loop(
        selector,
        lambda name, args, **kwargs: {
            "ok": False,
            "tool": name,
            "error": {"code": "POST_NOT_FOUND", "message": "없음"},
        },
    )

    assert result["status"] == "partial"
    assert result["tools_failed"] == [
        {"tool": "get_post", "code": "POST_NOT_FOUND", "message": "없음"}
    ]
    assert result["result"]["answer"] == "일부 결과"


def test_loop_does_not_execute_tools_on_finalize():
    selector = FakeSelector(
        [Selection(tool_calls=[ToolCall("search_posts", {"query": "x"})])],
        final=Selection(tool_calls=[ToolCall("search_posts", {"query": "y"})]),
    )
    called = []

    result = run_loop(
        selector,
        lambda name, args, **kwargs: called.append((name, args)),
        max_steps=1,
    )

    assert called == []
    assert result["status"] == "insufficient"
    assert result["stop_reason"] == "max_steps"
    assert result["can_continue"] is True


def test_loop_finalizes_on_successful_repeat():
    selector = FakeSelector(
        [
            Selection(tool_calls=[ToolCall("search_posts", {"query": "RAG"}, id="t1")]),
            Selection(tool_calls=[ToolCall("search_posts", {"query": " rag "}, id="t2")]),
        ],
        final=Selection(final="반복 중단"),
    )
    calls = []
    logs = []

    def executor(name, args, **kwargs):
        calls.append((name, args))
        return {"ok": True, "tool": name, "result": {"count": 1}}

    result = run_loop(selector, executor, run_logger=logs.append)

    assert len(calls) == 1
    assert result["status"] == "partial"
    assert result["stop_reason"] == "repeated_call"
    assert result["can_continue"] is True
    assert result["steps"] == 3
    assert result["result"]["answer"] == "반복 중단"
    assert len(selector.finalize_calls) == 1
    assert any(
        message.get("tool_call_id") == "t2" and "repeated" in message.get("content", "")
        for message in selector.finalize_calls[0]
    )
    assert logs[0]["steps_detail"][1]["skipped"] is True


def test_loop_retries_error_once_then_finalizes():
    error = {
        "ok": False,
        "tool": "get_post",
        "error": {"code": "POST_NOT_FOUND", "message": "없음"},
    }
    selector = FakeSelector(
        [
            Selection(tool_calls=[ToolCall("get_post", {"post_id": "x"}, id="t1")]),
            Selection(tool_calls=[ToolCall("get_post", {"post_id": "x"}, id="t2")]),
            Selection(tool_calls=[ToolCall("get_post", {"post_id": "x"}, id="t3")]),
        ],
        final=Selection(final="오류 종료"),
    )
    calls = []

    def executor(name, args, **kwargs):
        calls.append((name, args))
        return error

    result = run_loop(selector, executor)

    assert len(calls) == 2
    assert len(result["tools_failed"]) == 2
    assert result["stop_reason"] == "repeated_call"
    assert result["steps"] == 4
    assert len(selector.finalize_calls) == 1


def test_loop_allows_same_tool_with_different_arguments():
    selector = FakeSelector(
        [
            Selection(tool_calls=[ToolCall("search_posts", {"query": "RAG"})]),
            Selection(tool_calls=[ToolCall("search_posts", {"query": "embedding"})]),
            Selection(final="완료"),
        ]
    )
    calls = []

    def executor(name, args, **kwargs):
        calls.append(args["query"])
        return {"ok": True, "tool": name, "result": {"count": 1}}

    result = run_loop(selector, executor)

    assert calls == ["RAG", "embedding"]
    assert result["stop_reason"] == "final"


def test_loop_links_trace_id_and_step_to_executor():
    selector = FakeSelector(
        [
            Selection(tool_calls=[ToolCall("search_posts", {"query": "RAG"})]),
            Selection(final="완료"),
        ]
    )
    captured = []

    def executor(name, args, **kwargs):
        captured.append(kwargs)
        return {"ok": True, "tool": name, "result": {"count": 1}}

    run_loop(selector, executor)

    assert captured[0]["trace_id"] == "run-1"
    assert captured[0]["step"] == 1


def test_loop_limits_tool_result(monkeypatch):
    monkeypatch.setattr(config, "AGENT_TOOL_MAX_CHARS", 500)
    selector = FakeSelector(
        [
            Selection(tool_calls=[ToolCall("search_posts", {"query": "RAG"})]),
            Selection(final="완료"),
        ]
    )
    logs = []

    def executor(name, args, **kwargs):
        return {
            "ok": True,
            "tool": name,
            "result": {"results": [{"snippet": "문장입니다. " * 1000}]},
        }

    run_loop(selector, executor, run_logger=logs.append)

    tool_message = next(
        message for message in selector.calls[1] if message["role"] == "tool"
    )
    payload = json.loads(tool_message["content"])

    assert payload["truncated"]["truncated"] is True
    assert len(json.dumps(payload["result"], ensure_ascii=False)) <= 500
    assert logs[0]["truncated"] is True


def test_loop_applies_global_context_budget(monkeypatch):
    monkeypatch.setattr(config, "AGENT_TOOL_MAX_CHARS", 8000)
    monkeypatch.setattr(config, "AGENT_CONTEXT_MAX_CHARS", 600)
    selector = FakeSelector(
        [
            Selection(tool_calls=[ToolCall("search_posts", {"query": "RAG"})]),
            Selection(final="완료"),
        ]
    )
    logs = []

    def executor(name, args, **kwargs):
        return {
            "ok": True,
            "tool": name,
            "result": {"results": [{"post_id": "p1", "snippet": "가" * 4000}]},
        }

    run_loop(selector, executor, run_logger=logs.append)

    tool_message = next(
        message for message in selector.calls[1] if message["role"] == "tool"
    )
    payload = json.loads(tool_message["content"])

    assert payload["stub"] is True
    assert logs[0]["truncated"] is True
    assert logs[0]["context_dropped"] == 1


def test_loop_records_run_log_without_answer_text():
    logs = []
    selector = FakeSelector(
        [
            Selection(tool_calls=[ToolCall("weekly_report", {"days": 7})]),
            Selection(final="비밀 답변"),
        ]
    )

    result = run_loop(
        selector,
        lambda name, args, **kwargs: {
            "ok": True,
            "tool": name,
            "result": {"days": 7, "post_count": 1},
        },
        run_logger=logs.append,
    )

    entry = logs[0]
    assert entry["trace_id"] == "run-1"
    assert entry["status"] == "answer"
    assert entry["route"] == "agent"
    assert entry["steps"] == result["steps"]
    assert entry["steps_detail"][0]["tool"] == "weekly_report"
    assert "비밀 답변" not in json.dumps(entry, ensure_ascii=False)


def test_loop_logs_workflow_run_with_recorder():
    decision = RouteDecision(route="workflow", workflow="writing_check", max_steps=3)
    logs = []

    def runner(decision, request, trace_id=None, recorder=None):
        recorder.record(
            step=1,
            tool="detect_duplicate",
            arguments={"title": "t", "body": "b"},
            response={"ok": True, "tool": "detect_duplicate", "result": {}},
            duration_ms=1.5,
            model="none",
        )
        return {
            "trace_id": trace_id,
            "status": "answer",
            "route": "workflow",
            "workflow": "writing_check",
            "result": {},
            "tools_used": ["detect_duplicate"],
            "tools_failed": [],
            "stop_reason": "final",
            "can_continue": False,
            "steps": 3,
            "elapsed_ms": 1,
            "error": None,
        }

    result = run_loop(
        FakeSelector([]),
        lambda *args, **kwargs: {},
        decision=decision,
        workflow_runner=runner,
        run_logger=logs.append,
    )

    assert result["workflow"] == "writing_check"
    assert logs[0]["route"] == "workflow"
    assert logs[0]["workflow"] == "writing_check"
    assert logs[0]["steps_detail"][0]["tool"] == "detect_duplicate"


def test_loop_stubs_calls_over_per_step_limit():
    selector = FakeSelector(
        [
            Selection(
                tool_calls=[
                    ToolCall("search_posts", {"query": f"q{index}"}, id=f"t{index}")
                    for index in range(4)
                ]
            ),
            Selection(final="완료"),
        ]
    )
    calls = []

    def executor(name, args, **kwargs):
        calls.append(args["query"])
        return {"ok": True, "tool": name, "result": {"count": 1}}

    result = run_loop(selector, executor)

    tool_messages = [
        message for message in selector.calls[1] if message["role"] == "tool"
    ]
    last = json.loads(tool_messages[-1]["content"])

    assert calls == ["q0", "q1", "q2"]
    assert len(tool_messages) == 4
    assert last["error"]["code"] == "NOT_EXECUTED"
    assert result["steps"] == 2
    assert result["stop_reason"] == "final"


def test_loop_starts_with_agent_system_prompt():
    selector = FakeSelector([Selection(final="답")])

    run_loop(selector, lambda name, args, **kwargs: {})

    system = selector.calls[0][0]
    assert system["role"] == "system"
    assert "반드시 search_posts" in system["content"]
    assert "snippet은 160자 미리보기" in system["content"]
    assert "summarize_thread를 호출하고" in system["content"]
    assert "weekly_report" in system["content"]
    assert "compose_draft" in system["content"]
    assert "문맥 교환 비용" in system["content"]


def test_loop_fills_sources_from_search_result():
    selector = FakeSelector(
        [
            Selection(tool_calls=[ToolCall("search_posts", {"tag": "rag"})]),
            Selection(final="RAG 글이 1개 있습니다."),
        ]
    )

    def executor(name, args, **kwargs):
        return {
            "ok": True,
            "tool": name,
            "result": {
                "mode": "browse",
                "count": 1,
                "results": [
                    {
                        "post_id": "p1",
                        "title": "RAG 글",
                        "score": None,
                        "source_type": "post",
                        "snippet": "내용",
                    }
                ],
            },
        }

    result = run_loop(selector, executor)

    assert result["status"] == "answer"
    assert result["result"]["sources"][0]["title"] == "RAG 글"
    assert result["result"]["related"][0]["post_id"] == "p1"
    assert result["result"]["max_score"] == 0.0


def test_loop_returns_partial_when_evidence_has_no_final():
    selector = FakeSelector(
        [
            Selection(tool_calls=[ToolCall("search_posts", {"tag": "rag"})]),
            Selection(final=""),
        ]
    )

    def executor(name, args, **kwargs):
        return {
            "ok": True,
            "tool": name,
            "result": {
                "mode": "browse",
                "count": 1,
                "results": [
                    {
                        "post_id": "p1",
                        "title": "RAG 글",
                        "score": None,
                        "source_type": "post",
                        "snippet": "내용",
                    }
                ],
            },
        }

    result = run_loop(selector, executor)

    assert result["status"] == "partial"
    assert result["stop_reason"] == "empty_final"
    assert result["can_continue"] is True
    assert "관련 글" in result["result"]["answer"]
    assert result["result"]["sources"][0]["post_id"] == "p1"


def test_loop_weekly_report_is_evidence():
    selector = FakeSelector(
        [
            Selection(tool_calls=[ToolCall("weekly_report", {"days": 7})]),
            Selection(final="이번 주 글은 3개입니다."),
        ]
    )

    def executor(name, args, **kwargs):
        return {
            "ok": True,
            "tool": name,
            "result": {"days": 7, "post_count": 3, "comment_count": 5},
        }

    result = run_loop(selector, executor)

    assert result["status"] == "answer"
    assert result["result"]["sources"] == []
    assert result["result"]["answer"] == "이번 주 글은 3개입니다."
