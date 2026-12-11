import pytest


def create_post(client, **overrides):
    data = {
        "title": "프로세스와 스레드 차이",
        "body": "문맥 교환 비용이 왜 다른지 궁금합니다.",
        "author": "student01",
        "tags": ["os"],
        **overrides,
    }
    response = client.post("/api/posts", json=data)
    assert response.status_code == 201
    return response.json()


def create_comment(client, post_id, body="좋은 질문이네요."):
    response = client.post(
        f"/api/posts/{post_id}/comments", json={"author": "student02", "body": body}
    )
    assert response.status_code == 201
    return response.json()


# 목록


def test_list_posts_is_empty_at_first(client):
    response = client.get("/api/posts")

    assert response.status_code == 200
    assert response.json() == []


def test_list_posts_shows_newest_first_with_tags_and_comment_count(client):
    first = create_post(client, title="첫 글", tags=["c", "pointer"])
    second = create_post(client, title="두 번째 글", tags=[])
    create_comment(client, first["id"])
    create_comment(client, first["id"])

    posts = client.get("/api/posts").json()

    assert [post["id"] for post in posts] == [second["id"], first["id"]]
    assert posts[1] == {
        "id": first["id"],
        "title": "첫 글",
        "author": "student01",
        "tags": ["c", "pointer"],
        "created_at": first["created_at"],
        "comment_count": 2,
    }
    assert posts[0]["comment_count"] == 0
    assert "body" not in posts[0]


def test_list_posts_filters_by_tag(client):
    rag_post = create_post(client, title="RAG 질문", tags=["rag", "embedding"])
    create_post(client, title="OS 질문", tags=["os"])

    # Query로 받은 Tag도 저장할 때와 같은 규칙으로 정규화한다.
    posts = client.get("/api/posts", params={"tag": "#RAG"}).json()

    assert [post["id"] for post in posts] == [rag_post["id"]]
    assert posts[0]["tags"] == ["rag", "embedding"]


def test_list_posts_with_unknown_tag_is_empty(client):
    create_post(client, tags=["os"])

    assert client.get("/api/posts", params={"tag": "없는태그"}).json() == []


# 상세


def test_get_post_includes_comments_oldest_first(client):
    post = create_post(client)
    create_comment(client, post["id"], body="첫 댓글")
    create_comment(client, post["id"], body="두 번째 댓글")

    response = client.get(f"/api/posts/{post['id']}")

    assert response.status_code == 200
    detail = response.json()
    assert detail["body"] == "문맥 교환 비용이 왜 다른지 궁금합니다."
    assert [comment["body"] for comment in detail["comments"]] == [
        "첫 댓글",
        "두 번째 댓글",
    ]


def test_get_missing_post_returns_404(client):
    response = client.get("/api/posts/999")

    assert response.status_code == 404
    assert response.json() == {"detail": "게시글을 찾을 수 없습니다."}


def test_get_post_with_non_numeric_id_returns_422(client):
    assert client.get("/api/posts/abc").status_code == 422


# 글 작성


def test_create_post_returns_saved_post(client):
    post = create_post(client, title="  앞뒤 공백 제목  ")

    assert post["title"] == "앞뒤 공백 제목"
    assert post["author"] == "student01"
    assert post["tags"] == ["os"]
    assert post["comments"] == []
    assert isinstance(post["id"], int)
    assert client.get(f"/api/posts/{post['id']}").json() == post


def test_create_post_normalizes_tags(client):
    post = create_post(client, tags=["#RAG", " rag ", "Embedding", ""])

    assert post["tags"] == ["rag", "embedding"]


def test_create_post_ignores_client_id_and_created_at(client):
    post = create_post(client, id=999, created_at="2000-01-01T00:00:00")

    assert post["id"] != 999
    assert post["created_at"] != "2000-01-01T00:00:00"


@pytest.mark.parametrize(
    "overrides",
    [
        {"title": "   "},
        {"title": "가" * 101},
        {"body": ""},
        {"body": "가" * 5001},
        {"author": "가" * 31},
        {"tags": ["a", "b", "c", "d", "e", "f"]},
        {"tags": ["가" * 21]},
    ],
)
def test_create_post_rejects_invalid_input(client, overrides):
    data = {
        "title": "제목",
        "body": "본문",
        "author": "student01",
        "tags": [],
        **overrides,
    }

    response = client.post("/api/posts", json=data)

    assert response.status_code == 422
    assert client.get("/api/posts").json() == []


def test_create_post_counts_tags_after_normalization(client):
    # 대소문자만 다른 Tag는 하나로 합쳐지므로 6개를 보내도 5개로 인정된다.
    post = create_post(client, tags=["a", "b", "c", "d", "e", "E"])

    assert post["tags"] == ["a", "b", "c", "d", "e"]


# 댓글 작성


def test_create_comment_returns_saved_comment(client):
    post = create_post(client)

    comment = create_comment(
        client, post["id"], body="  스레드는 주소 공간을 공유해요.  "
    )

    assert comment["author"] == "student02"
    assert comment["body"] == "스레드는 주소 공간을 공유해요."
    assert isinstance(comment["id"], int)
    assert client.get(f"/api/posts/{post['id']}").json()["comments"] == [comment]


def test_create_comment_on_missing_post_returns_404(client):
    response = client.post(
        "/api/posts/999/comments", json={"author": "student02", "body": "댓글"}
    )

    assert response.status_code == 404


def test_create_comment_rejects_blank_body(client):
    post = create_post(client)

    response = client.post(
        f"/api/posts/{post['id']}/comments", json={"author": "student02", "body": "  "}
    )

    assert response.status_code == 422
