"""질문과 가까운 청크를 Dense(코사인)로 찾고, 글 단위로 묶는다.

답변 근거 판정도 Dense 점수를 쓰므로, 검색 순위도 Dense 하나로 맞춘다.
"""

import json

import config
import llm
import repo


def _dot(a, b):
    # 임베딩은 L2 정규화되어 있으므로 내적 = 코사인
    return sum(x * y for x, y in zip(a, b))


def search(question, *, k=None, embed_fn=None, tag=None, days=None, include_ai_tags=False, keyword=None):
    k = k or config.TOP_K
    embed_fn = embed_fn or llm.embed
    qvec = embed_fn([question])[0]

    chunks = repo.all_chunks(
        tag=tag,
        days=days,
        include_ai_tags=include_ai_tags,
        keyword=keyword,
    )
    if not chunks:
        return []

    best = {}
    for chunk in chunks:
        raw = chunk.get("embedding")
        if not raw:
            continue
        score = _dot(qvec, json.loads(raw))
        previous = best.get(chunk["post_id"])
        if previous is None or score > previous[0]:
            best[chunk["post_id"]] = (score, chunk)

    ranked = sorted(best.items(), key=lambda item: -item[1][0])[:k]

    results = []
    for post_id, (score, chunk) in ranked:
        post = repo.get_post(post_id)
        if post is None:
            continue
        results.append(
            {
                "post_id": post["id"],
                "title": post["title"],
                "score": round(score, 4),
                "text": chunk["text"],
                "chunk_index": chunk["chunk_index"],
                "source_type": chunk["source_type"],
                "comment_id": chunk["comment_id"],
                "created_at": post["created_at"],
                "tags": post["tags"],
            }
        )
    return results


def search_chunks(
    question,
    *,
    k=None,
    embed_fn=None,
    tag=None,
    days=None,
    include_ai_tags=False,
    keyword=None,
):
    """청크 단위 후보. MMR 패키징용 vector를 포함한다."""
    k = k or config.RAG_CANDIDATES
    embed_fn = embed_fn or llm.embed
    qvec = embed_fn([question])[0]

    chunks = repo.all_chunks(
        tag=tag,
        days=days,
        include_ai_tags=include_ai_tags,
        keyword=keyword,
    )
    scored = []
    for chunk in chunks:
        raw = chunk.get("embedding")
        if not raw:
            continue
        vector = json.loads(raw)
        scored.append((_dot(qvec, vector), chunk, vector))
    scored.sort(key=lambda item: -item[0])

    results = []
    posts = {}
    for score, chunk, vector in scored[:k]:
        post_id = chunk["post_id"]
        if post_id not in posts:
            posts[post_id] = repo.get_post(post_id)
        post = posts[post_id]
        if post is None:
            continue
        results.append(
            {
                "post_id": post["id"],
                "title": post["title"],
                "score": round(score, 4),
                "text": chunk["text"],
                "chunk_index": chunk["chunk_index"],
                "source_type": chunk["source_type"],
                "comment_id": chunk["comment_id"],
                "vector": vector,
            }
        )
    return {"query_vec": qvec, "chunks": results}


def group_posts(chunks, k=None):
    """청크 후보 → 글 단위 대표 결과."""
    best = {}
    for chunk in chunks:
        previous = best.get(chunk["post_id"])
        if previous is None or chunk["score"] > previous["score"]:
            best[chunk["post_id"]] = chunk

    ranked = sorted(best.values(), key=lambda item: -item["score"])
    return ranked[: k or config.TOP_K]
    k = k or config.TOP_K
    embed_fn = embed_fn or llm.embed
    qvec = embed_fn([question])[0]

    chunks = repo.all_chunks(
        tag=tag,
        days=days,
        include_ai_tags=include_ai_tags,
        keyword=keyword,
    )
    if not chunks:
        return []

    # 글 단위 대표 청크 1개 (dense 최고 점수)
    best = {}
    for chunk in chunks:
        raw = chunk.get("embedding")
        if not raw:
            continue
        score = _dot(qvec, json.loads(raw))
        previous = best.get(chunk["post_id"])
        if previous is None or score > previous[0]:
            best[chunk["post_id"]] = (score, chunk)

    ranked = sorted(best.items(), key=lambda item: -item[1][0])[:k]

    results = []
    for post_id, (score, chunk) in ranked:
        post = repo.get_post(post_id)
        if post is None:
            continue
        results.append(
            {
                "post_id": post["id"],
                "title": post["title"],
                "score": round(score, 4),
                "text": chunk["text"],
                "chunk_index": chunk["chunk_index"],
                "source_type": chunk["source_type"],
                "comment_id": chunk["comment_id"],
            }
        )
    return results
