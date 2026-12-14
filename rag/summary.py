"""특정 글의 본문·댓글 요약.

generic RAG는 질문에 포함된 글 제목을 정확히 해석하지 못하고 다른 글의
댓글을 근거로 쓸 수 있다. 제목이 명시된 요약 요청은 글을 먼저 찾아
요청한 범위(본문/댓글/전체)만 요약한다.
"""

import re

import llm
import repo

SUMMARY_SYSTEM = """너는 학습 게시판의 글과 댓글을 요약한다.
- 주어진 범위 밖의 내용은 쓰지 않는다.
- 본문은 핵심 주장, 근거, 결론을 정리한다.
- 댓글은 작성자별 의견, 동의/반대, 제안을 구분한다.
- 없는 내용을 지어내지 않는다.
- 한국어로 3~6문장으로 정리한다."""

SCOPE_INSTRUCTIONS = {
    "post": "이번 요청은 본문 요약이다. 본문만 쓰고, 댓글 요약 섹션이나 '[댓글 요약]' 제목을 쓰지 않는다.",
    "comments": "이번 요청은 댓글 요약이다. 댓글만 쓰고, 본문 요약 섹션이나 '[글 요약]' 제목을 쓰지 않는다.",
    "all": "본문과 댓글을 각각 '[본문 요약]', '[댓글 요약]' 섹션으로 나눠 쓴다.",
}

SECTION_RE = re.compile(r"\[(?:글|본문|댓글)[^\]]*\]")

SUMMARY_WORDS = ("요약", "정리", "흐름", "내용", "반응")
COMMENT_WORDS = ("댓글", "코멘트")
POST_WORDS = ("본문", "글 내용", "본문 요약")
SCOPES = ("post", "comments", "all")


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


def _section(text, label):
    match = re.search(rf"\[{label}[^\]]*\]", text)
    if match is None:
        return None
    start = match.end()
    next_heading = SECTION_RE.search(text, start)
    end = next_heading.start() if next_heading else len(text)
    return text[start:end].strip()


def _strip_scope_sections(text, scope):
    if scope == "comments":
        return _section(text, "댓글") or text
    if scope == "post":
        return _section(text, "글") or _section(text, "본문") or text
    return text


def scope_from_question(question):
    return _scope_from_question(_normalize(question))


def _scope_from_question(normalized):
    has_comments = any(word in normalized for word in COMMENT_WORDS)
    has_post = any(word in normalized for word in POST_WORDS)
    if has_comments and has_post:
        return "all"
    if has_comments:
        return "comments"
    if has_post:
        return "post"
    return "all"


def summarize(post, scope="all", chat_fn=None):
    if scope not in SCOPES:
        raise ValueError(f"unknown scope: {scope}")

    comments = post.get("comments") or []
    if scope == "comments" and not comments:
        return "이 글에는 댓글이 없습니다."

    parts = [f"[글 제목] {post['title']}"]
    if scope in ("post", "all"):
        parts.append(f"[본문]\n{post['body']}")
    if scope in ("comments", "all"):
        if comments:
            parts.append(f"[댓글 {len(comments)}개]\n{_comments_text(post)}")
        else:
            parts.append("[댓글]\n(없음)")

    chat_fn = chat_fn or llm.chat
    answer = chat_fn(
        [
            {
                "role": "system",
                "content": f"{SUMMARY_SYSTEM}\n{SCOPE_INSTRUCTIONS[scope]}",
            },
            {"role": "user", "content": "\n\n".join(parts)},
        ],
        max_tokens=500,
    )
    answer = (answer or "").strip() or "요약을 생성하지 못했습니다."
    return _strip_scope_sections(answer, scope)


def _response(post, answer, scope):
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
        "scope": scope,
    }


def answer_post_summary(question, chat_fn=None):
    q = _normalize(question)
    if not any(word in q for word in SUMMARY_WORDS):
        return None

    post = find_named_post(question)
    if post is None:
        return None

    scope = scope_from_question(question)
    return _response(post, summarize(post, scope, chat_fn=chat_fn), scope)
