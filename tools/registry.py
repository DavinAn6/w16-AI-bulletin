"""MCP 스타일 tool registry.

- `list_tools()`는 이름·설명·inputSchema를 노출한다.
- `run()`은 인자를 검증하고 `{ok, tool, result|error}`를 반환한다.
- 호출은 메모리 링버퍼와 stdout 로그에 남긴다.
"""

import json
import logging
import sys
import time
from collections import deque
from datetime import datetime, timezone

from tools import handlers
from tools.errors import ToolError

logger = logging.getLogger("tools")
if not logger.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

_CALLS = deque(maxlen=100)

TOOLS = {
    "search_posts": {
        "description": "게시판 글을 키워드·태그·기간·의미로 검색해 관련 글 후보를 찾는다. 중복 판정에는 쓰지 않는다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": 200},
                "keyword": {"type": "string", "minLength": 1, "maxLength": 100},
                "tag": {"type": "string", "minLength": 1, "maxLength": 30},
                "days": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 365,
                },
                "include_ai_tags": {"type": "boolean", "default": False},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 10,
                    "default": 5,
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        "handler": handlers.search_posts,
    },
    "get_post": {
        "description": "글 ID로 본문과 댓글을 가져온다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "post_id": {"type": "string", "minLength": 1, "maxLength": 64},
            },
            "required": ["post_id"],
            "additionalProperties": False,
        },
        "handler": handlers.get_post,
    },
    "detect_duplicate": {
        "description": "새 글을 올리기 전에 비슷한 기존 글을 찾아 중복 의심 여부를 반환한다. 일반 검색에는 쓰지 않는다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "minLength": 1, "maxLength": 200},
                "body": {"type": "string", "maxLength": 5000, "default": ""},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 10,
                    "default": 3,
                },
            },
            "required": ["title"],
            "additionalProperties": False,
        },
        "handler": handlers.detect_duplicate,
    },
    "suggest_title": {
        "description": "글 본문으로 제목 후보를 제안한다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "body": {"type": "string", "minLength": 1, "maxLength": 5000},
                "title": {"type": "string", "maxLength": 200, "default": ""},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 5,
                    "default": 3,
                },
            },
            "required": ["body"],
            "additionalProperties": False,
        },
        "handler": handlers.suggest_title,
    },
    "suggest_tags": {
        "description": "새 글 제목·본문으로 태그 후보를 제안한다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "minLength": 1, "maxLength": 200},
                "body": {"type": "string", "maxLength": 5000, "default": ""},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 5,
                    "default": 5,
                },
            },
            "required": ["title"],
            "additionalProperties": False,
        },
        "handler": handlers.suggest_tags,
    },
    "weekly_report": {
        "description": "최근 N일 글·댓글 수와 상위 태그를 집계한다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "days": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 90,
                    "default": 7,
                },
            },
            "additionalProperties": False,
        },
        "handler": handlers.weekly_report,
    },
    "summarize_thread": {
        "description": "글 ID로 본문·댓글·전체를 요약한다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "post_id": {"type": "string", "minLength": 1, "maxLength": 64},
                "scope": {
                    "type": "string",
                    "enum": ["post", "comments", "all"],
                    "default": "all",
                },
            },
            "required": ["post_id"],
            "additionalProperties": False,
        },
        "handler": handlers.summarize_thread,
    },
}


def list_tools():
    return [
        {
            "name": name,
            "description": spec["description"],
            "inputSchema": spec["input_schema"],
        }
        for name, spec in TOOLS.items()
    ]


def _validate_value(name, spec, value):
    kind = spec.get("type")

    if kind == "string":
        if not isinstance(value, str):
            raise ToolError(
                "INVALID_ARGUMENTS",
                f"{name}은(는) 문자열이어야 합니다.",
                {"field": name, "reason": "type"},
            )
        value = value.strip()
        if len(value) < spec.get("minLength", 0):
            raise ToolError(
                "INVALID_ARGUMENTS",
                f"{name} 값이 필요합니다.",
                {"field": name, "reason": "minLength"},
            )
        if "maxLength" in spec and len(value) > spec["maxLength"]:
            raise ToolError(
                "INVALID_ARGUMENTS",
                f"{name}이(가) 너무 깁니다.",
                {"field": name, "reason": "maxLength"},
            )
        if "enum" in spec and value not in spec["enum"]:
            raise ToolError(
                "INVALID_ARGUMENTS",
                f"{name}은(는) {spec['enum']} 중 하나여야 합니다.",
                {"field": name, "reason": "enum"},
            )
        return value

    if kind == "integer":
        if not isinstance(value, int) or isinstance(value, bool):
            raise ToolError(
                "INVALID_ARGUMENTS",
                f"{name}은(는) 정수여야 합니다.",
                {"field": name, "reason": "type"},
            )
        if "minimum" in spec and value < spec["minimum"]:
            raise ToolError(
                "INVALID_ARGUMENTS",
                f"{name}은(는) {spec['minimum']} 이상이어야 합니다.",
                {"field": name, "reason": "minimum"},
            )
        if "maximum" in spec and value > spec["maximum"]:
            raise ToolError(
                "INVALID_ARGUMENTS",
                f"{name}은(는) {spec['maximum']} 이하여야 합니다.",
                {"field": name, "reason": "maximum"},
            )
        return value

    if kind == "boolean":
        if not isinstance(value, bool):
            raise ToolError(
                "INVALID_ARGUMENTS",
                f"{name}은(는) boolean이어야 합니다.",
                {"field": name, "reason": "type"},
            )
        return value

    raise ToolError(
        "INVALID_ARGUMENTS",
        f"{name}의 타입을 지원하지 않습니다.",
        {"field": name, "reason": "type"},
    )


def validate_arguments(schema, arguments):
    if not isinstance(arguments, dict):
        raise ToolError(
            "INVALID_ARGUMENTS",
            "arguments는 객체여야 합니다.",
            {"reason": "type"},
        )

    properties = schema.get("properties", {})
    unknown = set(arguments) - set(properties)
    if unknown:
        field = sorted(unknown)[0]
        raise ToolError(
            "INVALID_ARGUMENTS",
            f"알 수 없는 인자입니다: {field}",
            {"field": field, "reason": "unknown"},
        )

    cleaned = {}
    for name, spec in properties.items():
        if name not in arguments:
            if name in schema.get("required", []):
                raise ToolError(
                    "INVALID_ARGUMENTS",
                    f"{name} 값이 필요합니다.",
                    {"field": name, "reason": "required"},
                )
            if "default" in spec:
                cleaned[name] = spec["default"]
            continue

        cleaned[name] = _validate_value(name, spec, arguments[name])

    return cleaned


def _log_call(name, arguments, response, error_code, started):
    entry = {
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tool": name,
        "arguments": arguments,
        "ok": bool(response and response.get("ok")),
        "error": error_code,
        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
    }
    _CALLS.append(entry)
    logger.info("tool_call %s", json.dumps(entry, ensure_ascii=False, default=str))


def run(name, arguments=None):
    arguments = {} if arguments is None else arguments
    started = time.perf_counter()
    response = None
    error_code = None

    try:
        spec = TOOLS.get(name)
        if spec is None:
            raise ToolError(
                "UNKNOWN_TOOL",
                f"알 수 없는 tool입니다: {name}",
                {"tool": name},
            )

        cleaned = validate_arguments(spec["input_schema"], arguments)
        result = spec["handler"](cleaned)
        response = {"ok": True, "tool": name, "result": result}
    except ToolError as exc:
        error_code = exc.code
        response = {"ok": False, "tool": name, "error": exc.as_dict()}
    except Exception:
        logger.exception("tool failed: %s", name)
        error_code = "TOOL_FAILED"
        response = {
            "ok": False,
            "tool": name,
            "error": {
                "code": "TOOL_FAILED",
                "message": "도구 실행 중 오류가 발생했습니다.",
            },
        }
    finally:
        _log_call(name, arguments, response, error_code, started)

    return response


def call_log():
    return list(_CALLS)


def clear_call_log():
    _CALLS.clear()
