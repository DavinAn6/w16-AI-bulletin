"""DB를 비우고 data/seed_posts.json의 게시글과 댓글을 다시 넣는다.

실행: python -m scripts.seed
같은 명령으로 언제든 처음 상태로 되돌릴 수 있다.
"""

import json
from pathlib import Path

from app import db

SEED_PATH = Path(__file__).resolve().parent.parent / "data" / "seed_posts.json"


def main() -> None:
    posts = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    # 작성일 순으로 넣어서 id 순서와 시간 순서를 맞춘다.
    posts.sort(key=lambda post: post["created_at"])

    conn = db.connect()
    try:
        # 참조하는 테이블부터 지운다. AUTOINCREMENT 번호도 테이블과 함께 초기화된다.
        # chunks(RAG Index)도 비워지므로 seed 후에는 scripts.build_index를 다시 실행한다.
        conn.executescript(
            """
            DROP TABLE IF EXISTS chunks;
            DROP TABLE IF EXISTS post_tags;
            DROP TABLE IF EXISTS comments;
            DROP TABLE IF EXISTS posts;
            """
        )
        db.init_schema(conn)

        # API와 같은 db 함수를 써서 Tag 정규화 규칙도 똑같이 적용된다.
        for post in posts:
            post_id = db.create_post(
                conn,
                post["title"],
                post["body"],
                post["author"],
                post["tags"],
                created_at=post["created_at"],
            )
            for comment in sorted(post["comments"], key=lambda c: c["created_at"]):
                db.create_comment(
                    conn,
                    post_id,
                    comment["author"],
                    comment["body"],
                    created_at=comment["created_at"],
                )

        post_count = conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
        comment_count = conn.execute("SELECT COUNT(*) FROM comments").fetchone()[0]
        print(
            f"게시글 {post_count}개, 댓글 {comment_count}개를 넣었습니다. ({db.DB_PATH})"
        )
    finally:
        conn.close()


if __name__ == "__main__":
    main()
