"""최소 게시판 + AI 도우미 API 자리.

게시판 부분은 완성되어 있고, AI 부분(/api/rag/ask, /api/agent/run, 요약)은
ai/ 폴더에 직접 구현해서 연결하는 학습용 자리입니다.
"""
import os

from flask import Flask, jsonify, request, send_from_directory

import db

app = Flask(__name__, static_folder="static", static_url_path="")
app.json.ensure_ascii = False  # 한글을 그대로 응답


def bad_request(message):
    return jsonify({"error": message}), 400


# ───────── 화면 ─────────
@app.get("/")
def index():
    return send_from_directory("static", "index.html")


# ───────── 게시판 API ─────────
@app.get("/api/posts")
def api_list_posts():
    return jsonify(db.list_posts())


@app.get("/api/posts/<int:post_id>")
def api_get_post(post_id):
    post = db.get_post(post_id)
    if post is None:
        return jsonify({"error": f"{post_id}번 게시글이 없습니다."}), 404
    return jsonify(post)


@app.post("/api/posts")
def api_create_post():
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    body = (data.get("body") or "").strip()
    author = (data.get("author") or "").strip() or "anonymous"
    tags = data.get("tags") or []
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",")]
    tags = [t for t in tags if t]
    if not title or not body:
        return bad_request("제목과 본문은 필수입니다.")
    post_id = db.create_post(title, body, author, tags)
    # TODO(RAG): 새 글을 벡터 인덱스에 추가하세요. 안 하면 방금 쓴 글이 검색되지 않습니다.
    return jsonify({"id": post_id}), 201


@app.post("/api/posts/<int:post_id>/comments")
def api_add_comment(post_id):
    if db.get_post(post_id) is None:
        return jsonify({"error": f"{post_id}번 게시글이 없습니다."}), 404
    data = request.get_json(silent=True) or {}
    body = (data.get("body") or "").strip()
    author = (data.get("author") or "").strip() or "anonymous"
    if not body:
        return bad_request("댓글 내용은 필수입니다.")
    return jsonify({"id": db.add_comment(post_id, author, body)}), 201


# ───────── AI API (학습용 자리) ─────────
def not_implemented(what):
    return jsonify({"error": f"{what}은(는) 아직 구현되지 않았습니다. ai/ 폴더에 구현 후 연결하세요."}), 501


@app.post("/api/rag/ask")
def api_rag_ask():
    # 기대 응답: {"answer": str, "sources": [{"id": int, "title": str, "score": float}]}
    return not_implemented("RAG 질의응답")


@app.post("/api/agent/run")
def api_agent_run():
    # 기대 요청: {"input": str, "title"?: str, "body"?: str}
    # 기대 응답: {"answer": str, "tools_used": [str], "steps": [...], "suggestion"?: {...}}
    return not_implemented("Agent 실행")


@app.post("/api/posts/<int:post_id>/summary")
def api_summarize(post_id):
    # 기대 응답: {"summary": str}  (MCP tool summarize_thread를 재사용해도 좋습니다)
    return not_implemented("AI 요약")


if __name__ == "__main__":
    db.init_db()
    # macOS는 AirPlay 수신 모드가 5000번 포트를 써서 403이 날 수 있어 5001을 기본값으로 둔다
    app.run(debug=True, port=int(os.environ.get("PORT", 5001)))
