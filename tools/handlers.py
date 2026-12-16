"""Tool 구현. registry가 인자를 검증한 뒤 이 함수들을 호출한다."""

import json
import re

import config
import llm
import repo
from rag import retriever, summary as summary_rag
from rag.text import strip_fences
from tags import normalize_tags
from tools.errors import ToolError

TAG_SYSTEM = """너는 학습 게시판의 태그 추천기다.
제목과 본문을 읽고 태그 후보를 1~5개 제안한다.
- 소문자, 공백 없이, # 없이
- 본문에 실제로 등장하는 주제만
- JSON만 출력: {"tags": ["rag", "embedding"]}"""

COMPOSE_SYSTEM = """너는 학습 게시판의 글쓰기 도우미다.
- 주제와 참고 글을 바탕으로 새 글 초안을 만든다.
- 참고 글의 문장을 그대로 복사하지 말고 새 글로 재구성한다.
- 참고 글에 없는 내용은 사실처럼 단정하지 않는다.
- 현재 제목/본문 힌트가 있으면 의도와 내용을 유지하며 다듬는다.
- 제목과 본문만 JSON 하나로 출력한다: {"title": "...", "body": "..."}
- 제목은 40자 이내, 본문은 3~6문단으로 쓴다."""

TITLE_SYSTEM = """너는 학습 게시판의 제목 추천기다.
본문을 읽고 제목 후보를 1~3개 제안한다.
- 한국어, 40자 이내
- 본문에 없는 내용을 지어내지 않는다
- JSON만 출력: {"titles": ["...", "..."]}"""


def _candidate(result, snippet_len=160):
    return {
        "post_id": result["post_id"],
        "title": result["title"],
        "score": result["score"],
        "source_type": result["source_type"],
        "snippet": result["text"][:snippet_len],
        "created_at": result.get("created_at"),
        "tags": result.get("tags", []),
        "comment_count": result.get("comment_count") or 0,
    }


def search_posts(args):
    tag = args.get("tag")
    if tag is not None:
        normalized = normalize_tags([tag])
        if not normalized:
            raise ToolError(
                "INVALID_ARGUMENTS",
                "tag 값이 비어 있습니다.",
                {"field": "tag", "reason": "empty"},
            )
        tag = normalized[0]

    query = args.get("query")
    if query:
        results = retriever.search(
            query,
            k=args["limit"],
            tag=tag,
            days=args.get("days"),
            include_ai_tags=args.get("include_ai_tags", False),
            keyword=args.get("keyword"),
        )
        mode = "search"
    else:
        if not any([tag, args.get("days"), args.get("keyword")]):
            raise ToolError(
                "INVALID_ARGUMENTS",
                "query 또는 tag/days/keyword 중 하나가 필요합니다.",
                {"reason": "empty"},
            )
        posts = repo.list_posts_filtered(
            tag=tag,
            days=args.get("days"),
            include_ai_tags=args.get("include_ai_tags", False),
            keyword=args.get("keyword"),
            limit=args["limit"],
        )
        results = [
            {
                "post_id": post["id"],
                "title": post["title"],
                "score": None,
                "text": post["body"],
                "source_type": "post",
                "created_at": post["created_at"],
                "tags": post["tags"],
                "comment_count": post.get("comment_count") or 0,
            }
            for post in posts
        ]
        mode = "browse"

    if mode == "search" and results:
        top_score = max((r.get("score") or 0.0) for r in results)
        results = [
            r
            for r in results
            if (r.get("score") or 0.0) >= top_score - config.AGENT_SEARCH_MARGIN
        ]

    return {
        "mode": mode,
        "count": len(results),
        "results": [_candidate(r) for r in results],
    }


def get_post(args):
    post = repo.get_post(args["post_id"])
    if post is None:
        raise ToolError(
            "POST_NOT_FOUND",
            f"글을 찾을 수 없습니다: {args['post_id']}",
            {"post_id": args["post_id"]},
        )
    return {"post": post}


def _duplicate_level(max_score):
    if max_score >= config.DUPLICATE_THRESHOLD:
        return "duplicate"
    if max_score >= config.SIMILAR_THRESHOLD:
        return "similar"
    return "none"


def detect_duplicate(args):
    text = f"{args['title']}\n{args['body']}".strip()
    results = retriever.search(text, k=args["limit"])
    max_score = round(max((r["score"] for r in results), default=0.0), 4)
    level = _duplicate_level(max_score)
    return {
        "level": level,
        "is_duplicate": level == "duplicate",
        "threshold": config.DUPLICATE_THRESHOLD,
        "similar_threshold": config.SIMILAR_THRESHOLD,
        "max_score": max_score,
        "candidates": [_candidate(r) for r in results],
    }


def _parse_tags(raw):
    text = strip_fences(raw)
    try:
        data = json.loads(text, strict=False)
    except (json.JSONDecodeError, TypeError):
        raise ToolError("LLM_BAD_OUTPUT", "태그 제안 응답을 해석하지 못했습니다.")

    if isinstance(data, dict):
        values = data.get("tags")
    elif isinstance(data, list):
        values = data
    else:
        values = None

    if not isinstance(values, list):
        raise ToolError("LLM_BAD_OUTPUT", "태그 제안 응답에 tags 배열이 없습니다.")
    return normalize_tags(values)


def _contains_tag(text, tag):
    if tag.isascii():
        return re.search(rf"(?<![a-z0-9]){re.escape(tag)}(?![a-z0-9])", text) is not None
    return tag in text


def _fallback_tags(title, body, limit):
    text = f"{title}\n{body}".casefold()
    matched = [
        (tag, count)
        for tag, count in repo.tag_counts().items()
        if _contains_tag(text, tag)
    ]
    matched.sort(key=lambda item: (-item[1], item[0]))
    return [tag for tag, _ in matched[:limit]]


def suggest_tags(args):
    body = args["body"] or "(없음)"
    try:
        raw = llm.chat(
            [
                {"role": "system", "content": TAG_SYSTEM},
                {"role": "user", "content": f"[제목] {args['title']}\n[본문]\n{body}"},
            ],
            max_tokens=150,
        )
        tags = _parse_tags(raw)
    except Exception:
        tags = []

    if tags:
        return {"tags": tags[: args["limit"]], "source": "llm"}

    return {
        "tags": _fallback_tags(args["title"], args["body"], args["limit"]),
        "source": "fallback",
    }


def _parse_draft(raw):
    text = strip_fences(raw)
    try:
        data = json.loads(text, strict=False)
    except (json.JSONDecodeError, TypeError):
        raise ToolError("LLM_BAD_OUTPUT", "초안 응답을 해석하지 못했습니다.")
    if not isinstance(data, dict):
        raise ToolError("LLM_BAD_OUTPUT", "초안 응답이 객체가 아닙니다.")
    title = data.get("title")
    body = data.get("body")
    if not isinstance(title, str) or not isinstance(body, str):
        raise ToolError("LLM_BAD_OUTPUT", "초안에 title/body 문자열이 필요합니다.")
    title = title.strip()
    body = body.strip()
    if not title or not body:
        raise ToolError("LLM_BAD_OUTPUT", "초안 제목과 본문이 비어 있습니다.")
    return title[:200], body[:5000]


def compose_draft(args):
    topic = args["topic"].strip()
    title_hint = (args.get("title") or "").strip()
    body_hint = (args.get("body") or "").strip()

    search = search_posts({"query": topic, "limit": 3})
    results = search.get("results") or []
    references = []
    if results:
        top = results[0]
        post = None
        try:
            post = get_post({"post_id": top["post_id"]}).get("post")
        except ToolError:
            post = None
        if post is not None:
            references.append(
                f"[참고 글 1] {post.get('title', '')}\n"
                f"{(post.get('body') or '')[:2000]}"
            )
        else:
            references.append(
                f"[참고 글 1] {top.get('title', '')}\n{top.get('snippet', '')}"
            )
        for candidate in results[1:3]:
            references.append(
                f"[참고 글] {candidate.get('title', '')}\n"
                f"{candidate.get('snippet', '')}"
            )

    reference_text = "\n\n".join(references) if references else "(관련 게시글 없음)"
    prompt = "\n\n".join(
        [
            f"[주제] {topic}",
            f"[현재 제목 힌트] {title_hint or '(없음)'}",
            f"[현재 본문 힌트] {body_hint[:2000] or '(없음)'}",
            f"[참고 글]\n{reference_text}",
        ]
    )
    raw = llm.chat(
        [
            {"role": "system", "content": COMPOSE_SYSTEM},
            {"role": "user", "content": prompt},
        ],
        max_tokens=800,
    )
    title, body = _parse_draft(raw)
    tags_result = suggest_tags({"title": title, "body": body, "limit": 5})
    tags = list(tags_result.get("tags") or [])[:5]
    return {"title": title, "body": body, "tags": tags}


def weekly_report(args):
    return repo.weekly_stats(args["days"])


def summarize_thread(args):
    post = repo.get_post(args["post_id"])
    if post is None:
        raise ToolError(
            "POST_NOT_FOUND",
            f"글을 찾을 수 없습니다: {args['post_id']}",
            {"post_id": args["post_id"]},
        )
    return {
        "post_id": post["id"],
        "title": post["title"],
        "scope": args["scope"],
        "summary": summary_rag.summarize(post, args["scope"]),
    }


def _parse_titles(raw):
    text = strip_fences(raw)
    try:
        data = json.loads(text, strict=False)
    except (json.JSONDecodeError, TypeError):
        raise ToolError("LLM_BAD_OUTPUT", "제목 제안 응답을 해석하지 못했습니다.")

    if isinstance(data, dict):
        values = data.get("titles")
    elif isinstance(data, list):
        values = data
    else:
        values = None

    if not isinstance(values, list):
        raise ToolError("LLM_BAD_OUTPUT", "제목 제안 응답에 titles 배열이 없습니다.")

    out, seen = [], set()
    for value in values:
        if not isinstance(value, str):
            continue
        title = value.strip()[:200]
        key = title.lower()
        if not title or key in seen:
            continue
        seen.add(key)
        out.append(title)
    return out


def suggest_title(args):
    raw = llm.chat(
        [
            {"role": "system", "content": TITLE_SYSTEM},
            {
                "role": "user",
                "content": (
                    f"[현재 제목] {args['title'] or '(없음)'}\n"
                    f"[본문]\n{args['body']}"
                ),
            },
        ],
        max_tokens=200,
    )
    titles = _parse_titles(raw)
    return {"titles": titles[: args["limit"]]}
