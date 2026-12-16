from collections import Counter

import repo


def test_db_uses_wal_and_busy_timeout(db):
    with repo.db() as conn:
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        timeout = conn.execute("PRAGMA busy_timeout").fetchone()[0]

    assert mode == "wal"
    assert timeout >= 10000


def _seed(title, tags, days_ago, body="본문"):
    from datetime import datetime, timedelta, timezone

    created = (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat(
        timespec="seconds"
    )
    return repo.insert_seed_post(
        {"title": title, "body": body, "tags": tags, "_created_at": created}
    )


def test_list_posts_filtered_by_tag_and_days(db):
    _seed("최근 OS", ["os"], 1)
    _seed("오래된 OS", ["os"], 30)
    _seed("최근 RAG", ["rag"], 1)

    rows = repo.list_posts_filtered(tag="os", days=7)

    assert [row["title"] for row in rows] == ["최근 OS"]


def test_list_posts_filtered_by_keyword(db):
    _seed("문맥 교환 정리", ["os"], 1)
    _seed("동적 계획법", ["dp"], 1)

    rows = repo.list_posts_filtered(keyword="문맥")

    assert [row["title"] for row in rows] == ["문맥 교환 정리"]


def test_list_posts_filtered_includes_ai_tags(db):
    post_id = _seed("AI 태그 글", [], 1)
    repo.replace_ai_tags(post_id, ["rag"], "test")

    rows = repo.list_posts_filtered(tag="rag", include_ai_tags=True)

    assert [row["title"] for row in rows] == ["AI 태그 글"]
    assert repo.list_posts_filtered(tag="rag", include_ai_tags=False) == []



def test_tag_counts(db):
    _seed("A", ["rag", "os"], 1)
    _seed("B", ["rag"], 1)

    assert repo.tag_counts() == Counter({"rag": 2, "os": 1})


def test_tag_counts_merges_aliases(db):
    import json
    import repo

    first = _seed("canonical", ["embedding"], 1)
    second = _seed("old alias", ["embedding"], 1)
    with repo.db() as conn:
        conn.execute(
            "UPDATE posts SET tags = ? WHERE id = ?",
            (json.dumps(["embeddings"]), second),
        )

    assert repo.tag_counts() == Counter({"embedding": 2})
