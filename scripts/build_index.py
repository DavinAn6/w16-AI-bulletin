"""모든 게시글로 RAG Index(chunks 테이블)를 새로 만든다.

실행: python -m scripts.build_index
새 글·댓글이 생겼거나 seed를 다시 넣은 뒤에 실행한다.
Embedding API를 Chunk 20개당 1번 호출한다(Seed 기준 2번).
"""

from app import db, rag


def main() -> None:
    conn = db.connect()
    try:
        db.init_schema(conn)  # chunks 테이블이 아직 없으면 만든다.
        count = rag.build_index(conn)
        post_count = conn.execute(
            "SELECT COUNT(DISTINCT post_id) FROM chunks"
        ).fetchone()[0]
        print(
            f"게시글 {post_count}개에서 Chunk {count}개를 저장했습니다. ({db.DB_PATH})"
        )
    finally:
        conn.close()


if __name__ == "__main__":
    main()
