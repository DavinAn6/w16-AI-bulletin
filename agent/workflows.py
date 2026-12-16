"""Fixed Agent workflows."""

import time
import uuid

import config
from rag import summary as summary_rag
from tools import registry


def run_writing_check(draft, *, executor=None, trace_id=None, recorder=None):
    executor = executor or registry.run
    title = draft.get("title")
    body = draft.get("body")
    if not isinstance(title, str) or not isinstance(body, str):
        raise ValueError("draft title and body must be strings")
    title = title.strip()
    body = body.strip()
    if not title or not body:
        raise ValueError("draft title and body are required")

    started = time.perf_counter()
    trace_id = trace_id or uuid.uuid4().hex
    tools_used = []
    tools_failed = []
    result = {"duplicate": None, "titles": [], "tags": []}

    def call(name, arguments, step):
        started_call = time.perf_counter()
        response = executor(
            name,
            arguments,
            trace_id=trace_id,
            step=step,
        )
        if recorder is not None:
            recorder.record(
                step=step,
                tool=name,
                arguments=arguments,
                response=response,
                duration_ms=(time.perf_counter() - started_call) * 1000,
                model="default",
            )
        if response.get("ok"):
            tools_used.append(name)
            return response.get("result")
        error = response.get("error") or {}
        tools_failed.append(
            {
                "tool": name,
                "code": error.get("code", "TOOL_FAILED"),
                "message": error.get("message", ""),
            }
        )
        return None

    duplicate = call("detect_duplicate", {"title": title, "body": body}, 1)
    if duplicate is not None:
        result["duplicate"] = duplicate

    titles = call("suggest_title", {"body": body, "title": title}, 2)
    if titles is not None:
        result["titles"] = titles.get("titles", [])

    tags = call("suggest_tags", {"title": title, "body": body}, 3)
    if tags is not None:
        result["tags"] = tags.get("tags", [])

    if not tools_failed:
        status = "answer"
        stop_reason = "final"
        can_continue = False
    elif tools_used:
        status = "partial"
        stop_reason = "tool_error"
        can_continue = True
    else:
        status = "error"
        stop_reason = "tool_error"
        can_continue = False

    return {
        "trace_id": trace_id,
        "status": status,
        "route": "workflow",
        "workflow": "writing_check",
        "result": result,
        "tools_used": tools_used,
        "tools_failed": tools_failed,
        "stop_reason": stop_reason,
        "can_continue": can_continue,
        "steps": 3,
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
        "error": None,
    }


def run_post_summary(
    question,
    *,
    post_id=None,
    executor=None,
    trace_id=None,
    recorder=None,
):
    """제목 없는 글 요약: 후보 검색 → 선택(needs_choice) → 요약."""
    question = (question or "").strip()
    if not question:
        raise ValueError("question is required")
    if post_id is not None and not isinstance(post_id, str):
        raise ValueError("post_id must be a string")

    executor = executor or registry.run
    started = time.perf_counter()
    trace_id = trace_id or uuid.uuid4().hex
    scope = summary_rag.scope_from_question(question)
    tools_used = []
    tools_failed = []
    steps = 0

    def call(name, arguments, step):
        nonlocal steps
        steps = step
        started_call = time.perf_counter()
        response = executor(
            name,
            arguments,
            trace_id=trace_id,
            step=step,
        )
        if recorder is not None:
            recorder.record(
                step=step,
                tool=name,
                arguments=arguments,
                response=response,
                duration_ms=(time.perf_counter() - started_call) * 1000,
                model="default",
            )
        if response.get("ok"):
            tools_used.append(name)
        else:
            error = response.get("error") or {}
            tools_failed.append(
                {
                    "tool": name,
                    "code": error.get("code", "TOOL_FAILED"),
                    "message": error.get("message", ""),
                }
            )
        return response

    def candidate(item):
        return {
            "post_id": item.get("post_id"),
            "title": item.get("title", ""),
            "score": item.get("score"),
            "source_type": item.get("source_type", "post"),
            "snippet": item.get("snippet", ""),
            "comment_count": item.get("comment_count") or 0,
        }

    def summary_result(result, score=0.0):
        answer = result.get("summary") or ""
        return {
            "answer": answer,
            "sources": [
                {
                    "post_id": result.get("post_id"),
                    "title": result.get("title", ""),
                    "score": score,
                    "source_type": "post",
                    "snippet": answer[:120],
                }
            ],
            "related": [],
            "cases": [],
            "max_score": score,
            "needs_choice": False,
            "candidates": [],
            "scope": result.get("scope", scope),
        }

    def envelope(result, status, stop_reason, can_continue):
        return {
            "trace_id": trace_id,
            "status": status,
            "route": "workflow",
            "workflow": "post_summary",
            "result": result,
            "tools_used": tools_used,
            "tools_failed": tools_failed,
            "stop_reason": stop_reason,
            "can_continue": can_continue,
            "steps": steps,
            "elapsed_ms": round((time.perf_counter() - started) * 1000),
            "error": None,
        }

    def failure(message, candidates=()):
        return {
            "answer": message,
            "sources": [],
            "related": list(candidates),
            "cases": [],
            "max_score": 0.0,
            "needs_choice": False,
            "candidates": list(candidates),
            "scope": scope,
        }

    if post_id:
        response = call("summarize_thread", {"post_id": post_id, "scope": scope}, 1)
        if not response.get("ok"):
            return envelope(
                failure("요청한 글을 요약하지 못했습니다."),
                "error",
                "tool_error",
                False,
            )
        return envelope(
            summary_result(response.get("result") or {}),
            "answer",
            "final",
            False,
        )

    response = call("search_posts", {"query": question[:200], "limit": 5}, 1)
    if not response.get("ok"):
        return envelope(
            failure("요약할 글을 검색하지 못했습니다."),
            "error",
            "tool_error",
            False,
        )

    search = response.get("result") or {}
    raw = [item for item in search.get("results") or [] if isinstance(item, dict)]
    raw_top = round(
        max((float(item.get("score") or 0.0) for item in raw), default=0.0),
        4,
    )
    candidates = [
        item
        for item in raw
        if float(item.get("score") or 0.0) >= config.MIN_SIMILARITY
    ]
    top_score = round(
        max((float(item.get("score") or 0.0) for item in candidates), default=0.0),
        4,
    )

    if not candidates:
        result = failure(
            "요약할 글을 찾지 못했습니다. 제목이나 키워드를 조금 더 구체적으로 알려주세요.",
            [candidate(item) for item in raw],
        )
        result["max_score"] = raw_top
        return envelope(result, "insufficient", "final", False)

    trimmed = [candidate(item) for item in candidates]
    if len(candidates) > 1:
        margin = top_score - float(candidates[1].get("score") or 0.0)
        if margin < config.RAG_MARGIN:
            result = {
                "answer": "어떤 글을 요약할까요? 후보 중 하나를 선택해 주세요.",
                "sources": [],
                "related": trimmed,
                "cases": [],
                "max_score": top_score,
                "needs_choice": True,
                "candidates": trimmed,
                "scope": scope,
            }
            return envelope(result, "partial", "needs_choice", True)

    chosen = candidates[0]
    response = call(
        "summarize_thread",
        {"post_id": chosen["post_id"], "scope": scope},
        2,
    )
    if not response.get("ok"):
        result = failure(
            "글은 찾았지만 요약에 실패했습니다. 잠시 후 다시 시도해주세요.",
            [trimmed[0]],
        )
        result["max_score"] = top_score
        return envelope(result, "partial", "tool_error", True)

    return envelope(
        summary_result(response.get("result") or {}, score=top_score),
        "answer",
        "final",
        False,
    )
