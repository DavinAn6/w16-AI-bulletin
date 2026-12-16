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

from llm import LLMError
from tools import audit
from tools.definitions import TOOLS
from tools.errors import ToolError

logger = logging.getLogger("tools")
if not logger.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

_CALLS = deque(maxlen=100)


def list_tools():
    return [
        {
            "name": name,
            "description": spec["description"],
            "inputSchema": spec["input_schema"],
        }
        for name, spec in TOOLS.items()
    ]


def openai_tools():
    """Native function calling용 OpenAI tool schema."""
    return [
        {
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool["description"],
                "parameters": tool["inputSchema"],
            },
        }
        for tool in list_tools()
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
            {
                "field": field,
                "reason": "unknown",
                "allowed": sorted(properties),
            },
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


def _log_call(
    name,
    arguments,
    response,
    error_code,
    started,
    trace_id=None,
    step=None,
):
    entry = {
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "trace_id": trace_id,
        "step": step,
        "tool": name,
        "arguments": audit.redact_arguments(name, arguments),
        "ok": bool(response and response.get("ok")),
        "error": error_code,
        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
        **audit.result_summary(response),
    }
    _CALLS.append(entry)
    logger.info("tool_call %s", json.dumps(entry, ensure_ascii=False, default=str))
    audit.write(entry)


def run(name, arguments=None, *, trace_id=None, step=None):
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
    except LLMError:
        error_code = "LLM_FAILED"
        logger.warning("llm request failed in tool: %s", name)
        response = {
            "ok": False,
            "tool": name,
            "error": {
                "code": "LLM_FAILED",
                "message": "LLM 호출에 실패했습니다.",
            },
        }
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
        _log_call(
            name,
            arguments,
            response,
            error_code,
            started,
            trace_id,
            step,
        )

    return response


def call_log(trace_id=None):
    if trace_id is None:
        return list(_CALLS)
    return [entry for entry in _CALLS if entry.get("trace_id") == trace_id]


def clear_call_log():
    _CALLS.clear()
