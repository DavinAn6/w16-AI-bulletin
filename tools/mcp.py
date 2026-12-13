"""MCP adapter: JSON-RPC 2.0 `tools/list`·`tools/call` over HTTP.

core registry는 `{ok, tool, result|error}`를 유지한다.
이 모듈은 경계에서 MCP `CallToolResult`로 변환한다.

- `content`: 사람이 읽을 수 있는 JSON text
- `structuredContent`: core 응답 그대로 (에러 코드 보존)
- `isError`: core의 `ok` 반전
"""

import json

from tools import registry

PROTOCOL_VERSION = "2025-06-18"
SERVER_INFO = {"name": "ai-board-helper", "version": "0.1.0"}


def list_tools():
    return {"tools": registry.list_tools()}


def call_tool(name, arguments=None):
    response = registry.run(name, arguments or {})
    return {
        "content": [
            {
                "type": "text",
                "text": json.dumps(response, ensure_ascii=False),
            }
        ],
        "structuredContent": response,
        "isError": not response["ok"],
    }


def _result(request_id, result):
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _error(request_id, code, message, data=None):
    error = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": request_id, "error": error}


def handle(payload):
    """JSON-RPC 요청 하나를 처리한다. notification이면 None."""
    if not isinstance(payload, dict):
        return _error(None, -32600, "Invalid Request")

    if "id" not in payload:
        return None

    request_id = payload.get("id")
    method = payload.get("method")
    params = payload.get("params") or {}
    if not isinstance(params, dict):
        return _error(request_id, -32602, "Invalid params")

    if method == "initialize":
        return _result(
            request_id,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        )

    if method == "notifications/initialized":
        return None

    if method == "tools/list":
        return _result(request_id, list_tools())

    if method == "tools/call":
        name = params.get("name")
        if not isinstance(name, str) or not name.strip():
            return _error(request_id, -32602, "Invalid params", {"field": "name"})
        if name not in registry.TOOLS:
            return _error(
                request_id,
                -32602,
                f"Unknown tool: {name}",
                {"tool": name},
            )

        arguments = params.get("arguments", {})
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            return _error(
                request_id, -32602, "Invalid params", {"field": "arguments"}
            )

        return _result(request_id, call_tool(name, arguments))

    return _error(
        request_id,
        -32601,
        "Method not found",
        {"method": method},
    )
