"""태그 정규화와 태그 필터 (A + B)."""

import pytest

import repo


def test_normalize_lowercases_and_dedupes():
    assert repo.normalize_tags(["RAG", "rag", " Rag "]) == ["rag"]


def test_normalize_maps_aliases_and_keeps_unknown_korean():
    assert repo.normalize_tags(["#OS", " 운영체제 "]) == ["os"]
    assert repo.normalize_tags(["임베딩", "embedding", "embeddings"]) == [
        "embedding"
    ]
    assert repo.normalize_tags(["분산 시스템"]) == ["분산 시스템"]


def test_normalize_drops_non_strings():
    assert repo.normalize_tags([1, None, "ok", {"a": 1}]) == ["ok"]


def test_normalize_caps_at_five():
    tags = [f"tag{i}" for i in range(8)]
    assert repo.normalize_tags(tags) == tags[:5]


@pytest.mark.parametrize("value", [None, []])
def test_normalize_empty(value):
    assert repo.normalize_tags(value) == []


def make_post(client, **overrides):
    payload = {"title": "t", "body": "b", "author": "a", "tags": []}
    payload.update(overrides)
    res = client.post("/api/posts", json=payload)
    assert res.status_code == 201, res.get_json()
    return res.get_json()


def test_tag_filter_is_normalized(client):
    make_post(client, title="A", tags=["rag"])
    res = client.get("/api/posts?tag=RAG")
    assert res.get_json()["total"] == 1


def test_tag_filter_has_no_duplicates(client):
    make_post(client, title="A", tags=["RAG"])
    make_post(client, title="B", tags=["rag"])
    data = client.get("/api/posts?tag=RAG").get_json()
    assert data["total"] == 2
    assert len({p["id"] for p in data["posts"]}) == 2


def test_alias_map_is_one_step_and_normalized():
    from tags import TAG_ALIASES, tag_variants

    assert TAG_ALIASES
    assert not (set(TAG_ALIASES) & set(TAG_ALIASES.values()))
    for alias, canonical in TAG_ALIASES.items():
        assert alias == alias.strip().lower()
        assert "  " not in alias
        assert canonical and canonical == canonical.strip().lower()
    assert "embedding" in tag_variants("임베딩")
    assert "embeddings" in tag_variants("embedding")
    assert tag_variants("") == []


def test_tag_filter_matches_alias_input_and_old_stored_alias(client):
    import json
    import repo

    post1 = make_post(client, title="새 canonical 글", tags=["embedding"])
    post2 = make_post(client, title="예전 alias 글", tags=["embedding"])
    with repo.db() as conn:
        conn.execute(
            "UPDATE posts SET tags = ? WHERE id = ?",
            (json.dumps(["embeddings"]), post2["id"]),
        )

    for query in ("임베딩", "embeddings"):
        data = client.get(f"/api/posts?tag={query}").get_json()
        assert data["total"] == 2
        assert {p["id"] for p in data["posts"]} == {post1["id"], post2["id"]}


def test_tag_filter_matches_ai_tag_aliases(db):
    import repo

    post_id = repo.create_post(
        title="AI 태그 글", body="본문", author="a", tags=[]
    )["id"]
    repo.replace_ai_tags(post_id, ["embedding"], "test")

    rows = repo.list_posts_filtered(tag="임베딩", include_ai_tags=True)

    assert [row["id"] for row in rows] == [post_id]
