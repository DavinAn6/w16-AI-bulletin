"""게시글·댓글을 RAG 문서 텍스트로 변환한다."""

import config


def build_post_text(post):
    lines = [f"[제목] {post['title']}"]
    tags = post.get("tags") or []
    if tags:
        lines.append(f"[태그] {' '.join(tags)}")
    lines.append(f"[본문] {post['body']}")
    return "\n".join(lines)


def build_comment_text(post, comment):
    """댓글은 단독으로 의미가 약하므로 글 제목을 prefix로 붙인다."""
    body = (comment.get("body") or "").strip()
    if len(body) < config.MIN_COMMENT_CHARS:
        return None
    author = comment.get("author") or "익명"
    return f"[글: {post['title']}] [댓글 {author}] {body}"
