"""AI 태그 파생 데이터 (post_ai_tags)."""

import pytest

import autotag
import config
import llm
import repo
from tools import registry


@pytest.fixture(autouse=True)
def clear_tool_log():
    registry.clear_call_log()


def add_post(title, tags, vec):
    post = repo.create_post(title=title, body="본문", author="a", tags=tags)
    repo.replace_chunks(
        post["id"],
        [
            {
                "text": f"{title} 본문",
                "embedding": vec,
                "model": "test",
                "source_type": "post",
            }
        ],
    )
    return post


def test_generate_stores_ai_tags(db, monkeypatch):
    post = repo.create_post(
        title="dp 알고리즘", body="동적 계획법 정리", author="a", tags=[]
    )
    monkeypatch.setattr(
        autotag.registry,
        "run",
        lambda name, args: {"ok": True, "result": {"tags": ["dp", "algorithm"]}},
    )

    assert autotag.generate(post) == ["dp", "algorithm"]
    assert repo.ai_tags_for(post["id"]) == ["dp", "algorithm"]


def test_generate_reuses_suggest_tags_fallback(db, monkeypatch):
    repo.create_post(title="RAG 정리", body="RAG", author="a", tags=["rag"])
    post = repo.create_post(title="새 글", body="RAG", author="a", tags=[])
    monkeypatch.setattr(llm, "chat", lambda messages, **kw: "not json")

    assert autotag.generate(post) == ["rag"]
    assert repo.ai_tags_for(post["id"]) == ["rag"]


def test_generate_returns_none_on_tool_failure(db, monkeypatch):
    post = repo.create_post(title="t", body="b", author="a", tags=[])

    def fail(name, args):
        return {"ok": False, "error": {"code": "TOOL_FAILED"}}

    monkeypatch.setattr(autotag.registry, "run", fail)

    assert autotag.generate(post) is None
    assert repo.ai_tags_for(post["id"]) == []


def test_search_posts_can_include_ai_tags(db, monkeypatch):
    monkeypatch.setattr(llm, "embed", lambda texts: [[1.0, 0.0] for _ in texts])
    post = add_post("dp 알고리즘", [], [1.0, 0.0])
    repo.replace_ai_tags(post["id"], ["dp"], model="test")

    without = registry.run(
        "search_posts", {"query": "q", "tag": "dp", "limit": 5}
    )
    with_ai = registry.run(
        "search_posts",
        {"query": "q", "tag": "dp", "limit": 5, "include_ai_tags": True},
    )

    assert without["result"]["count"] == 0
    assert [r["title"] for r in with_ai["result"]["results"]] == ["dp 알고리즘"]


def test_include_ai_tags_must_be_boolean():
    result = registry.run(
        "search_posts", {"query": "q", "include_ai_tags": "yes"}
    )

    assert result["error"]["code"] == "INVALID_ARGUMENTS"
    assert result["error"]["details"] == {
        "field": "include_ai_tags",
        "reason": "type",
    }


def test_create_post_generates_ai_tags(client, monkeypatch):
    monkeypatch.setattr(config, "AUTO_TAG", True)
    monkeypatch.setattr(
        autotag.registry,
        "run",
        lambda name, args: {"ok": True, "result": {"tags": ["dp"]}},
    )

    post = client.post(
        "/api/posts",
        json={"title": "dp 글", "body": "동적 계획법", "author": "a"},
    ).get_json()

    assert repo.ai_tags_for(post["id"]) == ["dp"]


def test_ai_tags_do_not_change_display_tags(db):
    post = repo.create_post(title="t", body="b", author="a", tags=["작성자태그"])
    repo.replace_ai_tags(post["id"], ["dp"], model="test")

    assert repo.get_post(post["id"])["tags"] == ["작성자태그"]
    assert repo.ai_tags_for(post["id"]) == ["dp"]
