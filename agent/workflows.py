"""Fixed Agent workflows."""

import time
import uuid

from tools import registry


def run_writing_check(draft, *, executor=None, trace_id=None):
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

    def call(name, arguments):
        response = executor(name, arguments)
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

    duplicate = call("detect_duplicate", {"title": title, "body": body})
    if duplicate is not None:
        result["duplicate"] = duplicate

    titles = call("suggest_title", {"body": body, "title": title})
    if titles is not None:
        result["titles"] = titles.get("titles", [])

    tags = call("suggest_tags", {"title": title, "body": body})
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
