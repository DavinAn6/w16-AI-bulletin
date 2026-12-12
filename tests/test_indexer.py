"""인덱싱: 청크 생성·멱등성·자동 인덱싱·마이그레이션."""

import sqlite3

import pytest

import config
import llm
import repo
from rag import indexer


@pytest.fixture()
def mock_llm(monkeypatch):
    monkeypatch.setattr(config, "MOCK_LLM", True)


def make_post(**overrides):
    payload = {
        "title": "문맥 교환 비용",
        "body": "본문입니다. " * 30,
        "author": "student01",
        "tags": ["OS", "thread"],
    }
    payload.update(overrides)
    return repo.create_post(**payload)


def test_index_post_creates_post_and_comment_chunks(db, mock_llm):
    post = make_post()
    repo.add_comment(post["id"], "student02", "캐시와 TLB 때문입니다. 비용이 큽니다.")

    count = indexer.index_post(post["id"])

    chunks = repo.all_chunks()
    assert count == len(chunks)
    assert {c["source_type"] for c in chunks} == {"post", "comment"}
    comment_chunks = [c for c in chunks if c["source_type"] == "comment"]
    assert comment_chunks[0]["comment_id"]


def test_short_comment_is_not_indexed(db, mock_llm):
    post = make_post()
    repo.add_comment(post["id"], "student02", "저도요")

    indexer.index_post(post["id"])

    assert all(c["source_type"] == "post" for c in repo.all_chunks())


def test_index_post_is_idempotent(db, mock_llm):
    post = make_post()
    repo.add_comment(post["id"], "student02", "캐시와 TLB 때문입니다.")

    first = indexer.index_post(post["id"])
    second = indexer.index_post(post["id"])

    assert first == second
    assert len(repo.all_chunks()) == first


def test_index_all_missing_only_skips_indexed(db, mock_llm):
    indexed = make_post(title="이미 인덱싱됨")
    missing = make_post(title="아직 안 됨")
    indexer.index_post(indexed["id"])
    before = repo.count_chunks(indexed["id"])

    indexer.index_all(missing_only=True)

    assert repo.count_chunks(indexed["id"]) == before
    assert repo.count_chunks(missing["id"]) > 0


def test_submit_indexes_synchronously(db, mock_llm):
    post = make_post()
    indexer.submit(post["id"])
    assert repo.count_chunks(post["id"]) > 0


def test_init_db_migrates_old_chunks_table(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "old.db"))
    conn = sqlite3.connect(config.DB_PATH)
    conn.executescript(
        """
        CREATE TABLE posts (id TEXT PRIMARY KEY, title TEXT, body TEXT, author TEXT,
                            tags TEXT, created_at TEXT);
        CREATE TABLE comments (id TEXT PRIMARY KEY, post_id TEXT, author TEXT, body TEXT,
                               created_at TEXT);
        CREATE TABLE chunks (id TEXT PRIMARY KEY, post_id TEXT, chunk_index INTEGER,
                             text TEXT, embedding TEXT, model TEXT, created_at TEXT);
        INSERT INTO chunks VALUES ('c1', 'p1', 0, 't', '[]', NULL, '2026-01-01');
        """
    )
    conn.commit()
    conn.close()

    repo.init_db()

    with repo.db() as c:
        cols = {r["name"] for r in c.execute("PRAGMA table_info(chunks)")}
        row = c.execute("SELECT source_type FROM chunks WHERE id = 'c1'").fetchone()
    assert {"source_type", "comment_id"} <= cols
    assert row["source_type"] == "post"


def test_create_post_api_indexes_automatically(client, mock_llm):
    res = client.post(
        "/api/posts",
        json={"title": "자동 인덱싱", "body": "본문입니다. " * 10, "author": "a", "tags": ["os"]},
    )
    assert res.status_code == 201
    post_id = res.get_json()["id"]
    assert repo.count_chunks(post_id) > 0


def test_comment_api_indexes_automatically(client, mock_llm):
    res = client.post(
        "/api/posts",
        json={"title": "댓글 인덱싱", "body": "본문입니다. " * 10, "author": "a", "tags": ["os"]},
    )
    post_id = res.get_json()["id"]
    before = repo.count_chunks(post_id)

    res = client.post(
        f"/api/posts/{post_id}/comments",
        json={"author": "student02", "body": "캐시와 TLB 때문입니다. 문맥 교환 비용이 큽니다."},
    )

    assert res.status_code == 201
    assert repo.count_chunks(post_id) > before
    assert any(c["source_type"] == "comment" for c in repo.all_chunks())


def test_index_failure_does_not_fail_post_creation(client, mock_llm, monkeypatch):
    def boom(_texts):
        raise RuntimeError("embedding down")

    monkeypatch.setattr(llm, "embed", boom)

    res = client.post(
        "/api/posts",
        json={"title": "실패해도 저장", "body": "본문입니다.", "author": "a", "tags": ["os"]},
    )

    assert res.status_code == 201
    post_id = res.get_json()["id"]
    assert repo.get_post(post_id) is not None
    assert repo.count_chunks(post_id) == 0
