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
