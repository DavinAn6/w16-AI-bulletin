"""모든 SQL은 이 파일에만 둔다. 라우트는 함수만 호출한다.

DB를 PostgreSQL로 바꿀 때 이 파일만 교체하면 되도록 유지한다.
"""

import json
import sqlite3
import uuid
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config
from tags import TAG_ALIASES, normalize_tags, tag_variants

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


@contextmanager
def db():
    conn = sqlite3.connect(config.DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with db() as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(chunks)")}
        if "source_type" not in columns:
            conn.execute(
                "ALTER TABLE chunks ADD COLUMN source_type TEXT NOT NULL DEFAULT 'post'"
            )
        if "comment_id" not in columns:
            conn.execute("ALTER TABLE chunks ADD COLUMN comment_id TEXT")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _post(row):
    d = dict(row)
    d["tags"] = json.loads(d.get("tags") or "[]")
    return d


# --- posts ---


def list_posts_filtered(
    limit=20,
    offset=0,
    tag=None,
    days=None,
    include_ai_tags=False,
    keyword=None,
):
    if tag:
        normalized = normalize_tags([tag])
        tag = normalized[0] if normalized else None

    sql = (
        "SELECT p.*, "
        "(SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comment_count "
        "FROM posts p"
    )
    where, params = [], []
    if tag:
        variants = tag_variants(tag)
        marks = ",".join("?" for _ in variants)
        if include_ai_tags:
            where.append(
                f"(EXISTS (SELECT 1 FROM json_each(p.tags) "
                f"WHERE json_each.value IN ({marks})) "
                f"OR EXISTS (SELECT 1 FROM post_ai_tags ai "
                f"WHERE ai.post_id = p.id AND ai.tag IN ({marks})))"
            )
            params.extend(variants)
            params.extend(variants)
        else:
            where.append(
                f"EXISTS (SELECT 1 FROM json_each(p.tags) "
                f"WHERE json_each.value IN ({marks}))"
            )
            params.extend(variants)
    if days is not None:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(
            timespec="seconds"
        )
        where.append("p.created_at >= ?")
        params.append(cutoff)
    if keyword:
        where.append(
            "(instr(lower(p.title), lower(?)) > 0 "
            "OR instr(lower(p.body), lower(?)) > 0)"
        )
        params.extend([keyword, keyword])
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY p.created_at DESC LIMIT ? OFFSET ?"
    params += [limit, offset]

    with db() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_post(r) for r in rows]


def list_posts(limit=20, offset=0, tag=None):
    return list_posts_filtered(limit=limit, offset=offset, tag=tag)


def tag_counts():
    """작성자 태그 빈도. suggest_tags fallback용."""
    counts = Counter()
    with db() as conn:
        rows = conn.execute("SELECT tags FROM posts").fetchall()
    for row in rows:
        for tag in json.loads(row["tags"] or "[]"):
            counts[TAG_ALIASES.get(tag, tag)] += 1
    return counts


def count_posts(tag=None):
    if tag:
        normalized = normalize_tags([tag])
        tag = normalized[0] if normalized else None

    with db() as conn:
        if tag:
            variants = tag_variants(tag)
            marks = ",".join("?" for _ in variants)
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM posts p WHERE EXISTS "
                f"(SELECT 1 FROM json_each(p.tags) "
                f"WHERE json_each.value IN ({marks}))",
                variants,
            ).fetchone()
        else:
            row = conn.execute("SELECT COUNT(*) AS n FROM posts").fetchone()
    return row["n"]


def get_post(post_id):
    with db() as conn:
        row = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
        if row is None:
            return None
        comments = conn.execute(
            "SELECT id, author, body, created_at FROM comments "
            "WHERE post_id = ? ORDER BY created_at ASC",
            (post_id,),
        ).fetchall()
    post = _post(row)
    post["comments"] = [dict(c) for c in comments]
    return post


def create_post(title, body, author, tags):
    tags = normalize_tags(tags)
    post = {
        "id": str(uuid.uuid4()),
        "title": title,
        "body": body,
        "author": author,
        "tags": tags,
        "created_at": now(),
    }
    with db() as conn:
        conn.execute(
            "INSERT INTO posts (id, title, body, author, tags, created_at) "
            "VALUES (:id, :title, :body, :author, :tags, :created_at)",
            {**post, "tags": json.dumps(tags, ensure_ascii=False)},
        )
    return post


def title_exists(title):
    with db() as conn:
        row = conn.execute("SELECT 1 FROM posts WHERE title = ?", (title,)).fetchone()
    return row is not None


# --- comments ---


def add_comment(post_id, author, body):
    with db() as conn:
        if conn.execute("SELECT 1 FROM posts WHERE id = ?", (post_id,)).fetchone() is None:
            return None
        comment = {
            "id": str(uuid.uuid4()),
            "post_id": post_id,
            "author": author,
            "body": body,
            "created_at": now(),
        }
        conn.execute(
            "INSERT INTO comments (id, post_id, author, body, created_at) "
            "VALUES (:id, :post_id, :author, :body, :created_at)",
            comment,
        )
    return comment


# --- AI 태그 (파생 데이터) ---


def replace_ai_tags(post_id, tags, model):
    tags = normalize_tags(tags)
    with db() as conn:
        conn.execute("DELETE FROM post_ai_tags WHERE post_id = ?", (post_id,))
        for tag in tags:
            conn.execute(
                "INSERT INTO post_ai_tags (post_id, tag, model, created_at) "
                "VALUES (?, ?, ?, ?)",
                (post_id, tag, model, now()),
            )


def ai_tags_for(post_id):
    with db() as conn:
        rows = conn.execute(
            "SELECT tag FROM post_ai_tags WHERE post_id = ? ORDER BY rowid",
            (post_id,),
        ).fetchall()
    return [row["tag"] for row in rows]


# --- chunks (RAG) ---


def replace_chunks(post_id, chunks):
    """chunks: [{"text", "embedding", "model", "source_type", "comment_id"}]"""
    with db() as conn:
        conn.execute("DELETE FROM chunks WHERE post_id = ?", (post_id,))
        for i, ch in enumerate(chunks):
            conn.execute(
                "INSERT INTO chunks "
                "(id, post_id, chunk_index, text, embedding, model, created_at, source_type, comment_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    str(uuid.uuid4()),
                    post_id,
                    i,
                    ch["text"],
                    json.dumps(ch["embedding"]) if ch.get("embedding") is not None else None,
                    ch.get("model"),
                    now(),
                    ch.get("source_type") or "post",
                    ch.get("comment_id"),
                ),
            )


def all_chunks(tag=None, days=None, include_ai_tags=False, keyword=None):
    clauses, params = [], []
    if tag is not None:
        normalized = normalize_tags([tag])
        tag = normalized[0] if normalized else None

    if keyword:
        clauses.append(
            "(instr(lower(p.title), lower(?)) > 0 "
            "OR instr(lower(p.body), lower(?)) > 0)"
        )
        params.extend([keyword, keyword])
    if tag is not None:
        variants = tag_variants(tag)
        marks = ",".join("?" for _ in variants)
        if include_ai_tags:
            clauses.append(
                f"(EXISTS (SELECT 1 FROM json_each(p.tags) "
                f"WHERE json_each.value IN ({marks})) "
                f"OR EXISTS (SELECT 1 FROM post_ai_tags ai "
                f"WHERE ai.post_id = p.id AND ai.tag IN ({marks})))"
            )
            params.extend(variants)
            params.extend(variants)
        else:
            clauses.append(
                f"EXISTS (SELECT 1 FROM json_each(p.tags) "
                f"WHERE json_each.value IN ({marks}))"
            )
            params.extend(variants)
    if days is not None:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(
            timespec="seconds"
        )
        clauses.append("p.created_at >= ?")
        params.append(cutoff)

    sql = (
        "SELECT c.id, c.post_id, c.chunk_index, c.text, c.embedding, c.model, "
        "c.source_type, c.comment_id "
        "FROM chunks c JOIN posts p ON p.id = c.post_id"
    )
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)

    with db() as conn:
        rows = conn.execute(sql, tuple(params)).fetchall()
    return [dict(r) for r in rows]


def chunks_for_post(post_id):
    with db() as conn:
        rows = conn.execute(
            "SELECT id, post_id, chunk_index, text, embedding, model, source_type, comment_id "
            "FROM chunks WHERE post_id = ? ORDER BY chunk_index",
            (post_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def weekly_stats(days=7):
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(
        timespec="seconds"
    )
    with db() as conn:
        posts = conn.execute(
            "SELECT tags FROM posts WHERE created_at >= ?", (cutoff,)
        ).fetchall()
        comment_count = conn.execute(
            "SELECT COUNT(*) AS n FROM comments WHERE created_at >= ?", (cutoff,)
        ).fetchone()["n"]

    counts = Counter()
    for row in posts:
        counts.update(json.loads(row["tags"] or "[]"))

    return {
        "days": days,
        "post_count": len(posts),
        "comment_count": comment_count,
        "top_tags": [
            {"tag": tag, "count": count} for tag, count in counts.most_common(5)
        ],
    }


def count_chunks(post_id):
    with db() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM chunks WHERE post_id = ?", (post_id,)
        ).fetchone()
    return row["n"]


def list_post_ids():
    with db() as conn:
        rows = conn.execute("SELECT id FROM posts ORDER BY created_at DESC").fetchall()
    return [r["id"] for r in rows]


# --- seed ---


def reset_all():
    with db() as conn:
        conn.execute("DELETE FROM post_ai_tags")
        conn.execute("DELETE FROM chunks")
        conn.execute("DELETE FROM comments")
        conn.execute("DELETE FROM posts")


def insert_seed_post(post):
    pid = str(uuid.uuid4())
    with db() as conn:
        conn.execute(
            "INSERT INTO posts (id, title, body, author, tags, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                pid,
                post["title"],
                post["body"],
                post.get("author") or "seed",
                json.dumps(normalize_tags(post.get("tags")), ensure_ascii=False),
                post.get("_created_at") or post.get("created_at") or now(),
            ),
        )
        for c in post.get("comments") or []:
            conn.execute(
                "INSERT INTO comments (id, post_id, author, body, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    str(uuid.uuid4()),
                    pid,
                    c.get("author") or "seed",
                    c["body"],
                    c.get("_created_at") or c.get("created_at") or now(),
                ),
            )
    return pid
