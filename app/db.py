"""게시판 데이터 접근.

FastAPI에 의존하지 않는다. 웹 API뿐 아니라 seed script, 이후 별도 프로세스로 실행되는
MCP server도 같은 함수를 쓰기 때문이다. 연결은 호출하는 쪽이 열어서 첫 인자로 넘긴다.
"""

import sqlite3
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "bulletin.db"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def connect() -> sqlite3.Connection:
    # DB_PATH를 호출 시점에 읽는다. 테스트가 monkeypatch로 경로를 바꿀 수 있어야 해서
    # 기본 인자(def connect(path=DB_PATH))로 고정하지 않는다.
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    # FastAPI는 연결을 여는 dependency와 라우트 함수를 서로 다른 thread에서 실행할 수 있다.
    # 연결은 요청마다 새로 열고 공유하지 않으므로 같은 thread 검사를 끈다.
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    # SQLite는 외래 키 검사가 기본으로 꺼져 있어서 연결마다 켜야 한다.
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))


def normalize_tags(tags: list[str]) -> list[str]:
    """공백과 앞의 #을 지우고 소문자로 바꾼 뒤, 빈 값과 중복을 뺀다(입력 순서 유지).

    예: ["#RAG", " rag ", "Embedding", ""] -> ["rag", "embedding"]
    """
    result = []
    for tag in tags:
        name = tag.strip().lstrip("#").strip().lower()
        if name and name not in result:
            result.append(name)
    return result


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def list_posts(conn: sqlite3.Connection, tag: str | None = None) -> list[dict]:
    """게시글 목록. tag를 주면 그 Tag가 붙은 글만 돌려준다.

    tag도 저장할 때와 같은 규칙으로 정규화한다("#RAG" -> "rag").
    정규화 후 빈 값이면 필터 없이 전체를 돌려준다.
    """
    where, params = "", ()
    normalized = normalize_tags([tag]) if tag else []
    if normalized:
        where = "WHERE EXISTS (SELECT 1 FROM post_tags t WHERE t.post_id = p.id AND t.name = ?)"
        params = (normalized[0],)

    # f-string에는 위에서 정한 고정 조건문만 들어간다. 사용자 값은 항상 ? 로 넘긴다.
    rows = conn.execute(
        f"""
        SELECT p.id, p.title, p.author, p.created_at,
               (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id) AS comment_count
        FROM posts p
        {where}
        ORDER BY p.created_at DESC, p.id DESC
        """,
        params,
    ).fetchall()

    # 글마다 Tag를 따로 조회하지 않고 한 번에 가져와 글 번호별로 묶는다.
    tags_by_post: dict[int, list[str]] = {}
    for row in conn.execute("SELECT post_id, name FROM post_tags ORDER BY rowid"):
        tags_by_post.setdefault(row["post_id"], []).append(row["name"])

    return [
        {
            "id": row["id"],
            "title": row["title"],
            "author": row["author"],
            "tags": tags_by_post.get(row["id"], []),
            "created_at": row["created_at"],
            "comment_count": row["comment_count"],
        }
        for row in rows
    ]


def get_post(conn: sqlite3.Connection, post_id: int) -> dict | None:
    row = conn.execute(
        "SELECT id, title, body, author, created_at FROM posts WHERE id = ?",
        (post_id,),
    ).fetchone()
    if row is None:
        return None

    tags = [
        r["name"]
        for r in conn.execute(
            "SELECT name FROM post_tags WHERE post_id = ? ORDER BY rowid", (post_id,)
        )
    ]
    comments = [
        dict(r)
        for r in conn.execute(
            """
            SELECT id, author, body, created_at FROM comments
            WHERE post_id = ?
            ORDER BY created_at, id
            """,
            (post_id,),
        )
    ]
    return {**dict(row), "tags": tags, "comments": comments}


def create_post(
    conn: sqlite3.Connection,
    title: str,
    body: str,
    author: str,
    tags: list[str],
    created_at: str | None = None,
) -> int:
    """게시글을 저장하고 새 id를 돌려준다. created_at은 seed처럼 과거 날짜를 넣을 때만 넘긴다."""
    created_at = created_at or now_iso()
    # 글과 Tag를 한 트랜잭션으로 묶는다. 중간에 실패하면 Tag 없는 글이 남지 않게 모두 취소된다.
    with conn:
        cursor = conn.execute(
            "INSERT INTO posts (title, body, author, created_at) VALUES (?, ?, ?, ?)",
            (title, body, author, created_at),
        )
        post_id = cursor.lastrowid
        conn.executemany(
            "INSERT INTO post_tags (post_id, name) VALUES (?, ?)",
            [(post_id, name) for name in normalize_tags(tags)],
        )
    return post_id


def create_comment(
    conn: sqlite3.Connection,
    post_id: int,
    author: str,
    body: str,
    created_at: str | None = None,
) -> dict:
    created_at = created_at or now_iso()
    with conn:
        cursor = conn.execute(
            "INSERT INTO comments (post_id, author, body, created_at) VALUES (?, ?, ?, ?)",
            (post_id, author, body, created_at),
        )
    return {
        "id": cursor.lastrowid,
        "author": author,
        "body": body,
        "created_at": created_at,
    }


def list_chunks(conn: sqlite3.Connection) -> list[dict]:
    """RAG Index 전체를 원본 Post 제목과 함께 읽는다. 질문 Vector와 비교할 대상이다.

    순서(chunks.id)를 고정해 두면 Score가 같을 때도 매번 같은 순위가 나온다.
    """
    rows = conn.execute(
        """
        SELECT c.post_id, c.chunk_index, c.text, c.embedding, c.embed_model, c.dim,
               p.title
        FROM chunks c
        JOIN posts p ON p.id = c.post_id
        ORDER BY c.id
        """
    ).fetchall()
    return [dict(row) for row in rows]


def replace_chunks(conn: sqlite3.Connection, rows: list[tuple]) -> None:
    """RAG Index 전체를 새 Chunk로 바꾼다.

    rows: (post_id, chunk_index, text, embedding bytes, embed_model, dim) 목록.
    삭제와 저장을 한 트랜잭션으로 묶는다. 저장 중 실패하면 삭제도 취소되어 기존 Index가 남는다.
    """
    with conn:
        conn.execute("DELETE FROM chunks")
        conn.executemany(
            """
            INSERT INTO chunks (post_id, chunk_index, text, embedding, embed_model, dim)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
