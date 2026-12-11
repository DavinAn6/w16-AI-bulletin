"""SQLite 접근 함수. 게시판 로직은 여기 모아 두고, Flask/MCP/Agent가 같이 쓴다."""
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).parent
DB_PATH = BASE / "data" / "board.db"
SEED_PATH = BASE / "seed" / "posts.json"

SCHEMA = """
CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    author TEXT NOT NULL,
    tags TEXT NOT NULL DEFAULT '[]',      -- JSON 배열 (단순화를 위해 별도 테이블로 나누지 않음)
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL REFERENCES posts(id),
    author TEXT NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def connect():
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def now():
    return datetime.now().isoformat(timespec="seconds")


def _post_row(row):
    d = dict(row)
    d["tags"] = json.loads(d["tags"])
    return d


def init_db(reset=False):
    if reset and DB_PATH.exists():
        DB_PATH.unlink()
    with connect() as conn:
        conn.executescript(SCHEMA)
        if conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0] == 0:
            seed(conn)


def seed(conn):
    posts = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    for p in posts:
        conn.execute(
            "INSERT INTO posts (id, title, body, author, tags, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (p["id"], p["title"], p["body"], p["author"], json.dumps(p["tags"], ensure_ascii=False), p["created_at"]),
        )
        for c in p["comments"]:
            conn.execute(
                "INSERT INTO comments (post_id, author, body, created_at) VALUES (?, ?, ?, ?)",
                (p["id"], c["author"], c["body"], c["created_at"]),
            )
    print(f"seed: {len(posts)}개 게시글 입력")


def list_posts():
    with connect() as conn:
        rows = conn.execute(
            """SELECT p.*, COUNT(c.id) AS comment_count
               FROM posts p LEFT JOIN comments c ON c.post_id = p.id
               GROUP BY p.id ORDER BY p.created_at DESC"""
        ).fetchall()
    return [_post_row(r) for r in rows]


def get_post(post_id):
    with connect() as conn:
        row = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
        if row is None:
            return None
        post = _post_row(row)
        post["comments"] = [dict(c) for c in conn.execute(
            "SELECT * FROM comments WHERE post_id = ? ORDER BY created_at", (post_id,))]
    return post


def all_posts_with_comments():
    """RAG 인덱싱용: 모든 게시글을 댓글까지 포함해 반환."""
    return [get_post(p["id"]) for p in list_posts()]


def create_post(title, body, author, tags):
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO posts (title, body, author, tags, created_at) VALUES (?, ?, ?, ?, ?)",
            (title, body, author, json.dumps(tags, ensure_ascii=False), now()),
        )
        return cur.lastrowid


def add_comment(post_id, author, body):
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO comments (post_id, author, body, created_at) VALUES (?, ?, ?, ?)",
            (post_id, author, body, now()),
        )
        return cur.lastrowid


if __name__ == "__main__":
    # python db.py --reset  : DB를 지우고 seed 데이터로 다시 채운다
    init_db(reset="--reset" in sys.argv)
