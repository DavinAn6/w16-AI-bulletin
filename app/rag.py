"""RAG Index 만들기: Post → RAG Document → Chunk → Embedding → chunks 테이블.

FastAPI에 의존하지 않는다. scripts/build_index.py가 호출한다.
"""

import sqlite3

from app import db, llm

# Chunk 크기는 제목 머리줄을 뺀 Document 기준 글자 수다. Day 3 검색 품질을 보고 조정한다.
CHUNK_SIZE = 500
CHUNK_OVERLAP = 100
EMBED_BATCH_SIZE = 20  # 한 요청에 담는 최대 Chunk 수


def to_document(post: dict) -> str:
    """Post 하나(db.get_post 결과)를 RAG Document 텍스트로 합친다.

    작성자와 작성일은 넣지 않는다. 닉네임과 날짜는 의미 검색에 도움이 되지 않고
    잡음만 더하기 때문이다. 비어 있는 항목(Tag 없음, 댓글 없음)은 줄째 뺀다.
    """
    lines = [f"제목: {post['title']}"]
    if post["tags"]:
        lines.append(f"태그: {', '.join(post['tags'])}")
    lines += ["본문:", post["body"]]
    if post["comments"]:
        lines.append("댓글:")
        lines += [f"- {comment['body']}" for comment in post["comments"]]
    return "\n".join(lines)


def split_chunks(document: str, title: str) -> list[str]:
    """Document를 CHUNK_SIZE 글자씩, 앞 Chunk와 CHUNK_OVERLAP 글자가 겹치게 자른다.

    예: 1,036자 → [0:500], [400:900], [800:1036]. 500자 이하면 Chunk 1개.
    두 번째 Chunk부터는 앞에 "제목:" 줄을 붙인다. 그 Chunk만 검색돼도 어느 글인지 알 수 있게.
    """
    pieces = []
    start = 0
    while True:
        pieces.append(document[start : start + CHUNK_SIZE])
        # 이번 Chunk가 Document 끝에 닿았으면 멈춘다.
        # 계속 가면 이미 담은 overlap만으로 된 Chunk가 하나 더 생긴다.
        if start + CHUNK_SIZE >= len(document):
            break
        start += CHUNK_SIZE - CHUNK_OVERLAP

    return [pieces[0]] + [f"제목: {title}\n{piece}" for piece in pieces[1:]]


def build_index(conn: sqlite3.Connection) -> int:
    """모든 Post로 RAG Index를 새로 만들고 저장한 Chunk 수를 돌려준다.

    Embedding을 전부 만든 뒤에만 DB를 바꾼다. 중간에 API 호출이 실패하면
    예외가 그대로 올라가고 기존 Index는 그대로 남는다.
    """
    # 1) Post → Document → Chunk (메모리)
    chunks = []  # (post_id, chunk_index, text)
    for summary in db.list_posts(conn):
        post = db.get_post(conn, summary["id"])
        texts = split_chunks(to_document(post), post["title"])
        chunks += [(post["id"], i, text) for i, text in enumerate(texts)]

    # 2) Embedding (한 요청에 최대 EMBED_BATCH_SIZE개)
    texts = [text for _, _, text in chunks]
    vectors = []
    for i in range(0, len(texts), EMBED_BATCH_SIZE):
        vectors += list(
            llm.embed(texts[i : i + EMBED_BATCH_SIZE], "RETRIEVAL_DOCUMENT")
        )

    # 3) 한 트랜잭션으로 기존 Index를 교체
    model = llm.env("GEMINI_EMBED_MODEL")
    rows = [
        (post_id, index, text, vector.tobytes(), model, llm.EMBED_DIM)
        for (post_id, index, text), vector in zip(chunks, vectors, strict=True)
    ]
    db.replace_chunks(conn, rows)
    return len(rows)
