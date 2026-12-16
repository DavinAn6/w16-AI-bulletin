from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

import autotag
import config
import llm
import repo
from agent import loop as agent_loop
from agent import router as agent_router
from agent import runlog as agent_runlog
from agent import selector as agent_selector
from agent import workflows as agent_workflows
from rag import answer, indexer
from tools import mcp, registry

STATIC_DIR = Path(__file__).parent / "static"

app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="")


def err(message, status=400):
    return jsonify({"error": message}), status


def int_arg(name, default, lo, hi):
    try:
        value = int(request.args.get(name, default))
    except (TypeError, ValueError):
        value = default
    return max(lo, min(value, hi))


def run_agent(payload):
    def workflow_runner(
        decision,
        request_payload,
        trace_id=None,
        recorder=None,
    ):
        if decision.workflow == "writing_check":
            return agent_workflows.run_writing_check(
                request_payload.get("draft") or {},
                trace_id=trace_id,
                recorder=recorder,
            )
        if decision.workflow == "post_summary":
            return agent_workflows.run_post_summary(
                request_payload.get("question") or "",
                post_id=request_payload.get("post_id"),
                trace_id=trace_id,
                recorder=recorder,
            )
        raise NotImplementedError(f"workflow is not implemented: {decision.workflow}")

    loop = agent_loop.AgentLoop(
        router=agent_router.RequestRouter(),
        selector=agent_selector.LlmToolSelector(),
        executor=registry.run,
        tools=registry.openai_tools(),
        workflow_runner=workflow_runner,
    )
    return loop.run(payload)


# --- 화면 ---


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


# --- 게시판 API ---


@app.get("/api/posts")
def api_list_posts():
    limit = int_arg("limit", 20, 1, 100)
    offset = int_arg("offset", 0, 0, 10_000)
    tag = (request.args.get("tag") or "").strip() or None
    return jsonify(
        {
            "posts": repo.list_posts(limit=limit, offset=offset, tag=tag),
            "total": repo.count_posts(tag=tag),
        }
    )


@app.get("/api/posts/<post_id>")
def api_get_post(post_id):
    post = repo.get_post(post_id)
    if post is None:
        return err("post not found", 404)
    return jsonify(post)


@app.post("/api/posts")
def api_create_post():
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    body = (data.get("body") or "").strip()
    author = (data.get("author") or "").strip() or "anonymous"
    tags = data.get("tags") or []

    if not title or not body:
        return err("title and body are required")
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        return err("tags must be a list of strings")

    post = repo.create_post(title=title, body=body, author=author, tags=tags)

    try:
        indexer.submit(post["id"])
    except Exception:
        app.logger.exception("indexing failed for post %s", post["id"])

    if config.AUTO_TAG:
        try:
            autotag.generate(post)
        except Exception:
            app.logger.exception("ai tagging failed for post %s", post["id"])

    return jsonify(post), 201


@app.post("/api/posts/<post_id>/comments")
def api_add_comment(post_id):
    data = request.get_json(silent=True) or {}
    body = (data.get("body") or "").strip()
    author = (data.get("author") or "").strip() or "anonymous"

    if not body:
        return err("body is required")

    comment = repo.add_comment(post_id=post_id, author=author, body=body)
    if comment is None:
        return err("post not found", 404)

    # 댓글은 별도 청크다. 글 단위로 재인덱싱(멱등).
    try:
        indexer.submit(post_id)
    except Exception:
        app.logger.exception("indexing failed for post %s", post_id)

    return jsonify(comment), 201


# --- AI (Day 3 / Day 5) ---


@app.get("/api/tools")
def api_list_tools():
    return jsonify({"tools": registry.list_tools()})


@app.get("/api/tools/logs")
def api_tool_logs():
    trace_id = request.args.get("trace_id") or None
    return jsonify({"calls": registry.call_log(trace_id=trace_id)})


@app.post("/api/tools/<name>")
def api_run_tool(name):
    data = request.get_json(silent=True)
    arguments = data.get("arguments", {}) if isinstance(data, dict) else data
    result = registry.run(name, arguments)

    if result["ok"]:
        return jsonify(result)

    status = {
        "INVALID_ARGUMENTS": 400,
        "UNKNOWN_TOOL": 404,
        "POST_NOT_FOUND": 404,
        "LLM_BAD_OUTPUT": 502,
        "LLM_FAILED": 502,
        "TOOL_FAILED": 500,
    }.get(result["error"]["code"], 500)
    return jsonify(result), status


@app.post("/mcp")
def mcp_endpoint():
    payload = request.get_json(silent=True)
    if payload is None:
        return (
            jsonify(
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": "Parse error"},
                }
            ),
            400,
        )

    response = mcp.handle(payload)
    if response is None:
        return "", 204
    return jsonify(response)


@app.post("/api/rag/ask")
def api_rag_ask():
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    if not question:
        return err("question is required")

    try:
        result = answer.answer_question(question)
    except Exception:
        app.logger.exception("rag answer failed")
        return err("answer generation failed", 502)

    return jsonify(result)


@app.post("/api/agent/run")
def api_agent_run():
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return err("JSON object is required")

    raw_intent = payload.get("intent")
    if raw_intent is not None and not isinstance(raw_intent, str):
        return err("intent must be a string")
    intent = (raw_intent or "auto").lower()
    question = payload.get("question")
    if intent != "writing_check" and not (
        isinstance(question, str) and question.strip()
    ):
        return err("question is required")

    try:
        result = run_agent(payload)
    except ValueError as exc:
        return err(str(exc))
    except NotImplementedError as exc:
        return (
            jsonify(
                {
                    "status": "error",
                    "error": {
                        "code": "NOT_IMPLEMENTED",
                        "message": str(exc),
                    },
                }
            ),
            501,
        )
    except llm.LLMError:
        return (
            jsonify(
                {
                    "status": "error",
                    "error": {
                        "code": "LLM_FAILED",
                        "message": "LLM 호출에 실패했습니다.",
                    },
                }
            ),
            502,
        )
    except Exception:
        app.logger.exception("agent run failed")
        return (
            jsonify(
                {
                    "status": "error",
                    "error": {
                        "code": "AGENT_FAILED",
                        "message": "agent run failed",
                    },
                }
            ),
            502,
        )

    status_code = 502 if result.get("status") == "error" else 200
    return jsonify(result), status_code


@app.get("/api/agent/runs")
def api_agent_runs():
    return jsonify(
        {
            "runs": agent_runlog.recent(
                limit=int_arg("limit", 20, 1, 100),
                trace_id=request.args.get("trace_id"),
            )
        }
    )


def main():
    repo.init_db()
    app.run(debug=True, port=5001)


if __name__ == "__main__":
    main()
