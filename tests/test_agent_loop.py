"""Agent loop skeleton with fake selector/executor."""

from agent.loop import AgentLoop
from agent.router import DefaultRouter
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


def run_loop(selector, executor, *, decision=None, max_steps=5):
    router = type("FakeRouter", (), {"route": lambda self, request: decision or RouteDecision(max_steps=max_steps)})()
    loop = AgentLoop(
        router=router,
        selector=selector,
        executor=executor,
        tools=[],
        max_steps=max_steps,
    )
    return loop.run({"question": "q"}, trace_id="run-1")


def test_loop_returns_final_answer_without_tool():
    selector = FakeSelector([Selection(final="답")])
    called = []

    result = run_loop(selector, lambda name, args: called.append((name, args)))

    assert result["status"] == "answer"
    assert result["result"]["answer"] == "답"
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

    def executor(name, args):
        calls.append((name, args))
        return {"ok": True, "tool": name, "result": {"count": 1}}

    result = run_loop(selector, executor)

    assert calls == [("search_posts", {"query": "x"})]
    assert result["status"] == "answer"
    assert result["result"]["answer"] == "완료"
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
        lambda name, args: {"ok": True, "tool": name, "result": {}},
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
        lambda name, args: {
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
        lambda name, args: called.append((name, args)),
        max_steps=1,
    )

    assert called == []
    assert result["status"] == "insufficient"
    assert result["stop_reason"] == "max_steps"
    assert result["can_continue"] is True
