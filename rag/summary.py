"""특정 글의 댓글 요약.

generic RAG는 질문에 포함된 글 제목을 정확히 해석하지 못하고 다른 글의
댓글을 근거로 쓸 수 있다. 제목이 명시된 댓글 요약 요청은 글을 먼저 찾아
그 글의 댓글만 요약한다.
"""

import re

import llm
import repo

SUMMARY_SYSTEM = """너는 게시판 글의 댓글 흐름을 정리한다.
- 아래 댓글만 근거로 답한다.
- 작성자별 의견, 동의/반대, 제안을 구분한다.
- 없는 내용을 지어내지 않는다.
- 한국어로 3~6문장으로 정리한다."""

COMMENT_WORDS = ("댓글", "코멘트")
SUMMARY_WORDS = ("요약", "정리", "흐름", "내용", "반응")


def _normalize(text):
    return " ".join(re.sub(r"[^\w가-힣]+", " ", (text or "").lower()).split())


def find_named_post(question):
    q = _normalize(question)
    matches = [
        post
        for post in repo.list_posts(limit=1000)
        if len(_normalize(post["title"])) >= 4 and _normalize(post["title"]) in q
    ]
    if not matches:
        return None
    best = max(matches, key=lambda post: len(_normalize(post["title"])))
    return repo.get_post(best["id"])


def _comments_text(post):
    return "\n".join(
        f"- {comment['author']}: {comment['body']}"
        for comment in post.get("comments") or []
    )


def summarize_comments(post, chat_fn=None):
    comments = post.get("comments") or []
    if not comments:
        return "이 글에는 댓글이 없습니다."

    chat_fn = chat_fn or llm.chat
    answer = chat_fn(
        [
            {"role": "system", "content": SUMMARY_SYSTEM},
            {
                "role": "user",
                "content": (
                    f"[글 제목] {post['title']}\n"
                    f"[댓글 {len(comments)}개]\n{_comments_text(post)}"
                ),
            },
        ],
        max_tokens=500,
    )
    return (answer or "").strip() or "댓글 요약을 생성하지 못했습니다."


def _response(post, answer):
    return {
        "answer": answer,
        "sources": [
            {
                "post_id": post["id"],
                "title": post["title"],
                "score": 0.0,
                "source_type": "post",
                "snippet": post["body"][:120],
            }
        ],
        "mode": "answer",
        "related": [],
        "cases": [],
        "max_score": 0.0,
    }


def answer_post_summary(question, chat_fn=None):
    q = _normalize(question)
    if not any(word in q for word in COMMENT_WORDS):
        return None
    if not any(word in q for word in SUMMARY_WORDS):
        return None

    post = find_named_post(question)
    if post is None:
        return None

    return _response(post, summarize_comments(post, chat_fn=chat_fn))
