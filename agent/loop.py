"""Agent loop.

selector가 다음 tool/final을 고르고, executor가 tool을 실행한다.
router는 요청당 1회 route/model/max_steps를 정한다.
run-level ledger, context budget, run log가 loop에 붙는다.
"""

import json
import time
import uuid

from agent import context, runlog
from agent.evidence import Evidence
from agent.ledger import CallLedger


AGENT_SYSTEM = """너는 학습 게시판 도우미다.
- 게시판 글과 tool 결과만 근거로 답한다. 근거가 없으면 모른다고 말한다.
- 게시판 학습 주제(OS, 네트워크, RAG, 알고리즘 등) 질문은 답하기 전에 반드시 search_posts를 먼저 호출한다. tool 결과 없이 바로 답하지 않는다.
- 목록/검색 질문: "이번 주 RAG 관련 글 있어?"처럼 주제와 기간이 함께 있으면 search_posts에 query 또는 tag와 days를 함께 넣는다.
- search_posts 결과의 snippet은 160자 미리보기다. 요약이라고 부르지 않는다.
- 목록 요청이면 제목·작성일·태그·링크·미리보기만 보여준다.
- 요약 요청이면 요약할 글마다 summarize_thread를 호출하고, 그 summary만 요약으로 쓴다. summarize_thread를 호출하지 않은 글을 요약이라고 쓰지 않는다.
- 전체 활동량/통계 질문에는 weekly_report를 쓴다.
- 특정 글 요약에는 get_post 또는 summarize_thread를 쓴다. 제목이 불확실하면 먼저 search_posts로 후보를 찾는다.
- 글 작성 점검은 writing_check workflow가 담당하므로 auto에서 detect_duplicate/suggest_title/suggest_tags를 호출하지 않는다.
- 새 글 초안 작성 요청에는 compose_draft를 쓴다.

예:
- "문맥 교환 비용이 왜 발생해?" → search_posts({"query": "문맥 교환 비용"})
- "이틀 전 문맥 교환 글 보여줘" → search_posts({"query": "문맥 교환", "days": 2}) → 제목/날짜/태그/미리보기
- "이틀 전 문맥 교환 글 요약해줘" → search_posts(...) → summarize_thread(post_id, scope) → summary만 사용
- "이번 주 RAG 관련 글 있어?" → search_posts({"query": "RAG", "days": 7})
- "이번 주 뭐가 올라왔어?" → weekly_report({"days": 7})
"""

INSUFFICIENT = (
    "게시판에서 이 질문에 답할 만한 근거를 찾지 못했습니다. "
    "다른 키워드로 다시 질문해주세요."
)
NO_DIRECT = "게시판에는 직접 답이 없습니다. 관련 글만 있습니다."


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
        run_logger=None,
    ):
        self.router = router
        self.selector = selector
        self.executor = executor
        self.tools = tools
        self.max_steps = max_steps
        self.max_tool_calls_per_step = max_tool_calls_per_step
        self.workflow_runner = workflow_runner
        self.run_logger = run_logger or runlog.write

    def run(self, request, *, trace_id=None):
        started = time.perf_counter()
        trace_id = trace_id or uuid.uuid4().hex
        decision = self.router.route(request)
        ledger = CallLedger()
        evidence = Evidence()
        recorder = runlog.StepRecorder()
        context_meta = {
            "chars_before": 0,
            "chars_after": 0,
            "dropped": 0,
            "truncated": False,
            "over_budget": False,
        }

        try:
            if decision.workflow:
                if self.workflow_runner is None:
                    raise NotImplementedError("workflow runner is not configured")
                result = self.workflow_runner(
                    decision,
                    request,
                    trace_id=trace_id,
                    recorder=recorder,
                )
                self._write_run(
                    trace_id=trace_id,
                    decision=decision,
                    response=result,
                    elapsed_ms=(time.perf_counter() - started) * 1000,
                    recorder=recorder,
                    context_meta=context_meta,
                    possible_exhaustion=ledger.possible_exhaustion,
                )
                return result

            if decision.route != "agent":
                raise NotImplementedError(f"route is not implemented: {decision.route}")

            messages = [
                {"role": "system", "content": AGENT_SYSTEM},
                {"role": "user", "content": request.get("question", "")},
            ]
            tools_used = []
            tools_failed = []
            steps = 0
            final = None
            stop_reason = "final"
            can_continue = False
            limit = max(1, min(decision.max_steps, self.max_steps))

            while steps < limit:
                messages, budget = context.apply_budget(messages)
                self._merge_context_meta(context_meta, budget)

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

                repeated = self._execute_calls(
                    selection.tool_calls,
                    messages=messages,
                    trace_id=trace_id,
                    step=steps,
                    model=decision.initial_model,
                    ledger=ledger,
                    recorder=recorder,
                    evidence=evidence,
                    tools_used=tools_used,
                    tools_failed=tools_failed,
                    context_meta=context_meta,
                )

                if repeated:
                    stop_reason = "repeated_call"
                    can_continue = True
                    if steps < limit:
                        messages, budget = context.apply_budget(messages)
                        self._merge_context_meta(context_meta, budget)
                        steps += 1
                        final_selection = self.selector.finalize(
                            messages,
                            model=decision.initial_model,
                        )
                        final = final_selection.final
                    break

            if evidence.has_evidence:
                if not final:
                    final = NO_DIRECT
                    if stop_reason == "final":
                        stop_reason = "empty_final"
                    can_continue = True
                    status = "partial"
                elif tools_failed or stop_reason != "final":
                    status = "partial"
                else:
                    status = "answer"
            elif tools_failed:
                status = "partial" if final else "error"
            elif stop_reason != "final" and final:
                status = "partial"
            else:
                final = INSUFFICIENT
                status = "insufficient"

            result = {
                "trace_id": trace_id,
                "status": status,
                "route": decision.route,
                "workflow": decision.workflow,
                "result": {
                    "answer": final or "",
                    "sources": evidence.sources,
                    "related": evidence.related,
                    "cases": evidence.cases,
                    "max_score": round(evidence.max_score, 4),
                },
                "tools_used": tools_used,
                "tools_failed": tools_failed,
                "stop_reason": stop_reason,
                "can_continue": can_continue,
                "steps": steps,
                "elapsed_ms": round((time.perf_counter() - started) * 1000),
                "error": None,
            }
            self._write_run(
                trace_id=trace_id,
                decision=decision,
                response=result,
                elapsed_ms=result["elapsed_ms"],
                recorder=recorder,
                context_meta=context_meta,
                possible_exhaustion=ledger.possible_exhaustion,
            )
            return result
        except Exception:
            self._write_run(
                trace_id=trace_id,
                decision=decision,
                response=None,
                elapsed_ms=(time.perf_counter() - started) * 1000,
                recorder=recorder,
                context_meta=context_meta,
                possible_exhaustion=ledger.possible_exhaustion,
            )
            raise

    def _execute_calls(
        self,
        tool_calls,
        *,
        messages,
        trace_id,
        step,
        model,
        ledger,
        recorder,
        evidence,
        tools_used,
        tools_failed,
        context_meta,
    ):
        repeated = False
        calls = list(tool_calls)

        for index, call in enumerate(calls):
            if index >= self.max_tool_calls_per_step:
                messages.append(
                    self._not_executed_message(
                        call,
                        "step당 tool 호출 한도를 넘었습니다.",
                    )
                )
                recorder.record(
                    step=step,
                    tool=call.name,
                    arguments=call.arguments,
                    response={
                        "ok": False,
                        "tool": call.name,
                        "error": {
                            "code": "NOT_EXECUTED",
                            "message": "step당 tool 호출 한도를 넘었습니다.",
                        },
                    },
                    duration_ms=0,
                    model=model,
                    skipped=True,
                )
                continue

            verdict = ledger.check(call.name, call.arguments)
            if verdict != "execute":
                repeated = True
                messages.append(self._repeated_message(call, verdict))
                recorder.record(
                    step=step,
                    tool=call.name,
                    arguments=call.arguments,
                    response=self._repeat_response(call, verdict),
                    duration_ms=0,
                    model=model,
                    skipped=True,
                )
                for rest in calls[index + 1 :]:
                    messages.append(self._not_executed_message(rest))
                    recorder.record(
                        step=step,
                        tool=rest.name,
                        arguments=rest.arguments,
                        response={
                            "ok": False,
                            "tool": rest.name,
                            "error": {
                                "code": "NOT_EXECUTED",
                                "message": "앞선 반복 호출로 실행하지 않았습니다.",
                            },
                        },
                        duration_ms=0,
                        model=model,
                        skipped=True,
                    )
                break

            call_started = time.perf_counter()
            response = self.executor(
                call.name,
                call.arguments,
                trace_id=trace_id,
                step=step,
            )
            duration_ms = (time.perf_counter() - call_started) * 1000
            ledger.record(call.name, call.arguments, response)
            recorder.record(
                step=step,
                tool=call.name,
                arguments=call.arguments,
                response=response,
                duration_ms=duration_ms,
                model=model,
            )

            if response.get("ok"):
                tools_used.append(call.name)
                evidence.add(call.name, call.arguments, response.get("result"))
            else:
                error = response.get("error") or {}
                tools_failed.append(
                    {
                        "tool": call.name,
                        "code": error.get("code", "TOOL_FAILED"),
                        "message": error.get("message", ""),
                    }
                )

            limited, truncated = self._limit_response(call.name, response)
            context_meta["truncated"] = context_meta["truncated"] or truncated
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id or call.name,
                    "content": json.dumps(
                        limited,
                        ensure_ascii=False,
                        default=str,
                    ),
                }
            )

        return repeated

    @staticmethod
    def _limit_response(name, response):
        if not response.get("ok") or "result" not in response:
            return response, False
        limited, meta = context.limit_tool_result(name, response["result"])
        if not meta.get("truncated"):
            return response, False
        return {**response, "result": limited, "truncated": meta}, True

    @staticmethod
    def _repeated_message(call, verdict):
        if verdict == "skip_success":
            payload = {
                "ok": True,
                "tool": call.name,
                "repeated": True,
                "message": "이미 성공한 호출입니다. 앞선 tool 결과를 사용하세요.",
            }
        else:
            payload = {
                "ok": False,
                "tool": call.name,
                "repeated": True,
                "error": {
                    "code": "REPEATED_ERROR",
                    "message": "같은 호출이 두 번 실패해 재실행하지 않습니다.",
                },
            }
        return {
            "role": "tool",
            "tool_call_id": call.id or call.name,
            "content": json.dumps(payload, ensure_ascii=False),
        }

    @staticmethod
    def _not_executed_message(call, message="앞선 반복 호출로 실행하지 않았습니다."):
        payload = {
            "ok": False,
            "tool": call.name,
            "error": {
                "code": "NOT_EXECUTED",
                "message": message,
            },
        }
        return {
            "role": "tool",
            "tool_call_id": call.id or call.name,
            "content": json.dumps(payload, ensure_ascii=False),
        }

    @staticmethod
    def _repeat_response(call, verdict):
        if verdict == "skip_success":
            return {"ok": True, "tool": call.name, "result": {"skipped": True}}
        return {
            "ok": False,
            "tool": call.name,
            "error": {
                "code": "REPEATED_ERROR",
                "message": "같은 호출이 두 번 실패해 재실행하지 않습니다.",
            },
        }

    @staticmethod
    def _merge_context_meta(meta, budget):
        meta["chars_before"] = budget["chars_before"]
        meta["chars_after"] = budget["chars_after"]
        meta["dropped"] += budget["dropped_tool_calls"]
        meta["truncated"] = meta["truncated"] or budget["truncated"]
        meta["over_budget"] = meta["over_budget"] or budget["over_budget"]

    def _write_run(
        self,
        *,
        trace_id,
        decision,
        response,
        elapsed_ms,
        recorder,
        context_meta,
        possible_exhaustion,
    ):
        response = response or {}
        entry = {
            "trace_id": trace_id,
            "route": decision.route if decision else None,
            "workflow": decision.workflow if decision else None,
            "model": decision.initial_model if decision else None,
            "status": response.get("status", "error"),
            "steps": response.get("steps", 0),
            "tools_used": response.get("tools_used", []),
            "tools_failed": response.get("tools_failed", []),
            "stop_reason": response.get("stop_reason", "exception"),
            "can_continue": response.get("can_continue", False),
            "duration_ms": round(elapsed_ms, 1),
            "context_chars": context_meta["chars_after"],
            "context_chars_before": context_meta["chars_before"],
            "context_chars_after": context_meta["chars_after"],
            "context_dropped": context_meta["dropped"],
            "truncated": context_meta["truncated"],
            "context_over_budget": context_meta["over_budget"],
            "escalated": False,
            "possible_exhaustion": possible_exhaustion,
            "steps_detail": recorder.entries,
        }
        self.run_logger(entry)
