"""Agent context budget: tool result trimming.

Day 5 Agent loop calls `limit_tool_result()` before appending a tool result
to the LLM messages. The tool/API response stays full; only the LLM context
is limited.
"""

import json

import config

ELLIPSIS = "…"


def _serialize(value):
    return json.dumps(value, ensure_ascii=False, default=str)


def trim_text(text, max_chars):
    """Return (trimmed, truncated). Prefer a sentence/newline boundary."""
    if max_chars <= 0 or len(text) <= max_chars:
        return text, False

    cut = text[:max_chars]
    boundary = max(cut.rfind(". "), cut.rfind("\n"))
    if boundary >= max(1, max_chars // 2):
        cut = cut[: boundary + 1]
    return cut.rstrip() + ELLIPSIS, True


def _shrink_strings(value, max_chars):
    if isinstance(value, str):
        return trim_text(value, max_chars)[0]
    if isinstance(value, list):
        return [_shrink_strings(item, max_chars) for item in value]
    if isinstance(value, dict):
        return {key: _shrink_strings(item, max_chars) for key, item in value.items()}
    return value


def _trim_get_post(result, max_chars):
    post = result["post"]
    original_chars = len(_serialize(result))
    trimmed = dict(post)

    body, body_truncated = trim_text(post.get("body", ""), max(400, max_chars // 2))
    trimmed["body"] = body

    comments = post.get("comments") or []
    kept = []
    comments_truncated = False
    for comment in comments:
        candidate = dict(comment)
        candidate["body"], _ = trim_text(candidate.get("body", ""), 500)
        trial = {**result, "post": {**trimmed, "comments": kept + [candidate]}}
        if len(_serialize(trial)) > max_chars:
            comments_truncated = True
            break
        kept.append(candidate)

    if len(kept) < len(comments):
        comments_truncated = True
    trimmed["comments"] = kept

    limited = {**result, "post": trimmed}
    while len(_serialize(limited)) > max_chars and len(trimmed["body"]) > 200:
        trimmed["body"], _ = trim_text(
            trimmed["body"], max(200, len(trimmed["body"]) * 3 // 4)
        )
        body_truncated = True

    meta = {
        "truncated": body_truncated or comments_truncated,
        "original_chars": original_chars,
        "body_truncated": body_truncated,
        "comments_truncated": comments_truncated,
    }
    return limited, meta


def limit_tool_result(name, result, max_chars=None):
    """Return (limited_result, meta). Does not mutate the original."""
    max_chars = config.AGENT_TOOL_MAX_CHARS if max_chars is None else max_chars
    original_chars = len(_serialize(result))
    if max_chars <= 0 or original_chars <= max_chars:
        return result, {"truncated": False, "original_chars": original_chars}

    if name == "get_post" and isinstance(result, dict) and isinstance(result.get("post"), dict):
        return _trim_get_post(result, max_chars)

    shrunk = _shrink_strings(result, max(200, max_chars // 4))
    if len(_serialize(shrunk)) <= max_chars:
        return shrunk, {"truncated": True, "original_chars": original_chars}

    return (
        {
            "truncated": True,
            "original_chars": original_chars,
            "preview": _serialize(result)[:max_chars],
        },
        {"truncated": True, "original_chars": original_chars},
    )


def _message_chars(messages):
    return len(_serialize(messages))


def _tool_payload(message):
    try:
        payload = json.loads(message.get("content") or "{}")
    except (json.JSONDecodeError, TypeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _tool_stub(message):
    payload = _tool_payload(message)
    result = payload.get("result")
    summary = {}
    post_ids = []

    if isinstance(result, dict):
        summary = {"result_keys": sorted(result)[:10]}
        for key, value in result.items():
            if isinstance(value, list):
                summary[f"{key}_count"] = len(value)

        if isinstance(result.get("post_id"), str):
            post_ids.append(result["post_id"])
        post = result.get("post")
        if isinstance(post, dict) and isinstance(post.get("id"), str):
            post_ids.append(post["id"])
        for key in ("results", "candidates", "posts", "related", "sources"):
            items = result.get(key)
            if not isinstance(items, list):
                continue
            for item in items:
                if isinstance(item, dict) and isinstance(item.get("post_id"), str):
                    post_ids.append(item["post_id"])

    stub = {
        "ok": bool(payload.get("ok")),
        "tool": payload.get("tool"),
        "stub": True,
        "summary": summary,
        "post_ids": list(dict.fromkeys(post_ids))[:10],
    }
    return {**message, "content": _serialize(stub)}


def apply_budget(messages, max_chars=None):
    """Global message budget. 오래된 tool 결과부터 stub으로 바꾼다."""
    max_chars = config.AGENT_CONTEXT_MAX_CHARS if max_chars is None else max_chars
    before = _message_chars(messages)
    meta = {
        "truncated": False,
        "chars_before": before,
        "chars_after": before,
        "dropped_tool_calls": 0,
        "over_budget": False,
    }
    if max_chars <= 0 or before <= max_chars:
        return messages, meta

    out = [dict(message) for message in messages]
    tool_indices = [
        index for index, message in enumerate(out) if message.get("role") == "tool"
    ]

    dropped = 0
    for index in tool_indices:
        if _message_chars(out) <= max_chars:
            break
        if _tool_payload(out[index]).get("stub"):
            continue
        out[index] = _tool_stub(out[index])
        dropped += 1

    for index in tool_indices:
        if _message_chars(out) <= max_chars:
            break
        payload = _tool_payload(out[index])
        out[index] = {
            **out[index],
            "content": _serialize(
                {"stub": True, "tool": payload.get("tool"), "truncated": True}
            ),
        }

    after = _message_chars(out)
    meta.update(
        {
            "truncated": after < before,
            "chars_after": after,
            "dropped_tool_calls": dropped,
            "over_budget": after > max_chars,
        }
    )
    return out, meta
