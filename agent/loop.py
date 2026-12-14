"""Agent loop skeleton.

selector가 다음 tool/final을 고르고, executor가 tool을 실행한다.
router는 요청당 1회 route/model/max_steps를 정한다.
"""

import json
import time
import uuid


class AgentLoop:
    def __init__(
        self,
        *,
        router,
        selector,
        executor,
        tools,
        max_steps=8,
        max_tool_calls_per_step=3,
        workflow_runner=None,
    ):
        self.router = router
        self.selector = selector
        self.executor = executor
        self.tools = tools
        self.max_steps = max_steps
        self.max_tool_calls_per_step = max_tool_calls_per_step
        self.workflow_runner = workflow_runner

    def run(self, request, *, trace_id=None):
        started = time.perf_counter()
        trace_id = trace_id or uuid.uuid4().hex
        decision = self.router.route(request)

        if decision.workflow:
            if self.workflow_runner is None:
                raise NotImplementedError("workflow runner is not configured")
            return self.workflow_runner(decision, request, trace_id=trace_id)

        if decision.route != "agent":
            raise NotImplementedError(f"route is not implemented: {decision.route}")

        messages = [{"role": "user", "content": request.get("question", "")}]
        tools_used = []
        tools_failed = []
        steps = 0
        final = None
        stop_reason = "final"
        can_continue = False
        limit = max(1, min(decision.max_steps, self.max_steps))

        while steps < limit:
            allow_tools = steps < limit - 1
            steps += 1

            if allow_tools:
                selection = self.selector.select(
                    messages,
                    self.tools,
                    model=decision.initial_model,
                )
            else:
                selection = self.selector.finalize(
                    messages,
                    model=decision.initial_model,
                )
                stop_reason = "max_steps"
                can_continue = True

            if selection.assistant_message:
                messages.append(selection.assistant_message)

            if not selection.tool_calls:
                final = selection.final
                break

            if not allow_tools:
                break

            for call in selection.tool_calls[: self.max_tool_calls_per_step]:
                response = self.executor(call.name, call.arguments)
                if response.get("ok"):
                    tools_used.append(call.name)
                else:
                    error = response.get("error") or {}
                    tools_failed.append(
                        {
                            "tool": call.name,
                            "code": error.get("code", "TOOL_FAILED"),
                            "message": error.get("message", ""),
                        }
                    )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id or call.name,
                        "content": json.dumps(response, ensure_ascii=False),
                    }
                )

        if final:
            status = "partial" if tools_failed or stop_reason != "final" else "answer"
        else:
            status = "insufficient"

        result = {
            "answer": final or "",
            "sources": [],
            "related": [],
            "cases": [],
            "max_score": 0.0,
        }
        return {
            "trace_id": trace_id,
            "status": status,
            "route": decision.route,
            "workflow": decision.workflow,
            "result": result,
            "tools_used": tools_used,
            "tools_failed": tools_failed,
            "stop_reason": stop_reason,
            "can_continue": can_continue,
            "steps": steps,
            "elapsed_ms": round((time.perf_counter() - started) * 1000),
            "error": None,
        }
