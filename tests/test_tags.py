"""태그 정규화와 태그 필터 (A + B)."""

import pytest

import repo


def test_normalize_lowercases_and_dedupes():
    assert repo.normalize_tags(["RAG", "rag", " Rag "]) == ["rag"]


def test_normalize_strips_hash_and_keeps_korean():
    assert repo.normalize_tags(["#OS", " 운영체제 "]) == ["os", "운영체제"]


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
