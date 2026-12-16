"""Day 1 게시판 API 회귀 테스트."""

import pytest


def make_post(client, **overrides):
    payload = {
        "title": "프로세스와 스레드 차이",
        "body": "문맥 교환 비용이 왜 발생하는지 궁금합니다.",
        "author": "student01",
        "tags": ["OS", "프로세스"],
    }
    payload.update(overrides)
    res = client.post("/api/posts", json=payload)
    assert res.status_code == 201, res.get_json()
    return res.get_json()


def test_create_post_returns_201_with_id(client):
    post = make_post(client)
    assert post["id"]
    assert post["title"] == "프로세스와 스레드 차이"
    assert post["tags"] == ["os", "process"]  # alias 사전까지 적용되어 저장된다
    assert post["created_at"]


def test_get_post_includes_comments(client):
    post = make_post(client)

    res = client.post(
        f"/api/posts/{post['id']}/comments",
        json={"author": "student02", "body": "캐시 미스 때문입니다."},
    )
    assert res.status_code == 201, res.get_json()

    res = client.get(f"/api/posts/{post['id']}")
    assert res.status_code == 200
    data = res.get_json()
    assert data["title"] == post["title"]
    assert len(data["comments"]) == 1
    assert data["comments"][0]["author"] == "student02"


def test_list_posts_filters_by_tag(client):
    make_post(client, title="A", tags=["OS"])
    make_post(client, title="B", tags=["RAG", "embedding"])

    all_posts = client.get("/api/posts").get_json()
    assert all_posts["total"] == 2

    os_posts = client.get("/api/posts?tag=OS").get_json()
    assert os_posts["total"] == 1
    assert os_posts["posts"][0]["title"] == "A"

    none_posts = client.get("/api/posts?tag=없는태그").get_json()
    assert none_posts["total"] == 0
    assert none_posts["posts"] == []


@pytest.mark.parametrize(
    "payload",
    [
        {"title": "", "body": "본문"},
        {"title": "제목", "body": "  "},
        {"title": "제목", "body": "본문", "tags": "not-a-list"},
        {"title": "제목", "body": "본문", "tags": [1, 2]},
    ],
)
def test_create_post_validation(client, payload):
    res = client.post("/api/posts", json=payload)
    assert res.status_code == 400
    assert "error" in res.get_json()


def test_get_missing_post_returns_404(client):
    res = client.get("/api/posts/does-not-exist")
    assert res.status_code == 404
    assert res.get_json()["error"] == "post not found"


def test_add_comment_to_missing_post_returns_404(client):
    res = client.post("/api/posts/nope/comments", json={"body": "안녕"})
    assert res.status_code == 404


def test_comment_requires_body(client):
    post = make_post(client)
    res = client.post(f"/api/posts/{post['id']}/comments", json={})
    assert res.status_code == 400


def test_agent_endpoint_requires_question(client):
    res = client.post("/api/agent/run", json={"request": "x"})

    assert res.status_code == 400
    assert "question" in res.get_json()["error"]


def test_static_pages_render(client):
    assert client.get("/").status_code == 200
    for page in [
        "post.html",
        "write.html",
        "assistant.html",
        "style.css",
        "common.js",
        "date.js",
    ]:
        assert client.get(f"/{page}").status_code == 200, page

    for page in ["", "post.html", "assistant.html", "write.html"]:
        html = client.get(f"/{page}").get_data(as_text=True)
        assert "/common.js" in html, page

    html = client.get("/assistant.html").get_data(as_text=True)
    assert "답변 근거" in html
    assert "참고 게시글" in html

    post_html = client.get("/post.html").get_data(as_text=True)
    assert "/api/tools/summarize_thread" in post_html
    assert "Day 3에 연결됩니다" not in post_html


def test_assistant_page_guards_duplicate_requests(client):
    html = client.get("/assistant.html").get_data(as_text=True)

    assert "let inFlight = false;" in html
    assert "if (inFlight) return;" in html
    assert "!e.isComposing" in html
    assert "inFlight = false;" in html


def test_write_page_connects_agent_writing_check(client):
    html = client.get("/write.html").get_data(as_text=True)

    assert "/api/agent/run" in html
    assert "writing_check" in html
    assert "draft" in html
    assert "duplicate" in html
    assert "titles" in html
    assert "tags" in html
    assert "Day 5에 연결됩니다" not in html
    assert "/api/posts" in html
    assert "comment_count" in html


def test_write_page_guards_duplicate_check_requests(client):
    html = client.get("/write.html").get_data(as_text=True)

    assert "let checkInFlight = false;" in html
    assert "if (checkInFlight) return;" in html
    assert "checkInFlight = false;" in html
    assert "data-title" in html
    assert "data-tag" in html


def test_assistant_page_connects_post_summary(client):
    html = client.get("/assistant.html").get_data(as_text=True)

    assert "글 요약" in html
    assert "/api/agent/run" in html
    assert "post_summary" in html
    assert "needs_choice" in html
    assert "data-post-id" in html
    assert "lastSummaryQuestion" in html


def test_assistant_page_uses_agent_for_free_chat(client):
    html = client.get("/assistant.html").get_data(as_text=True)

    assert "intent: 'auto'" in html
    assert "fetch('/api/agent/run'" in html
    assert "/api/rag/ask" not in html


def test_write_page_connects_compose_draft(client):
    html = client.get("/write.html").get_data(as_text=True)

    assert "AI 초안 채우기" in html
    assert "/api/tools/compose_draft" in html
    assert "let draftInFlight = false;" in html
    assert "if (draftInFlight) return;" in html
    assert "draftInFlight = false;" in html
    assert "topic" in html
    assert "/api/posts" in html


def test_assistant_page_shows_tool_usage(client):
    html = client.get("/assistant.html").get_data(as_text=True)

    assert 'id="tools"' in html
    assert "tools_used" in html
    assert "tools_failed" in html
    assert "사용한 tool" in html
    assert "실패한 tool" in html
    assert "comment_count" in html
