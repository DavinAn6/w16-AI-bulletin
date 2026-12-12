"""질문과 가까운 청크를 찾는다. 글 단위로 묶어 대표 청크 1개씩 반환."""

import json

import config
import llm
import repo


def _dot(a, b):
    # 임베딩은 L2 정규화되어 있으므로 내적 = 코사인
    return sum(x * y for x, y in zip(a, b))


def search(question, *, k=None, embed_fn=None):
    k = k or config.TOP_K
    embed_fn = embed_fn or llm.embed
    query = embed_fn([question])[0]

    best = {}
    for chunk in repo.all_chunks():
        raw = chunk.get("embedding")
        if not raw:
            continue
        score = _dot(query, json.loads(raw))
        previous = best.get(chunk["post_id"])
        if previous is None or score > previous[0]:
            best[chunk["post_id"]] = (score, chunk)

    ranked = sorted(best.values(), key=lambda pair: -pair[0])[:k]

    results = []
    for score, chunk in ranked:
        post = repo.get_post(chunk["post_id"])
        if post is None:
            continue
        results.append(
            {
                "post_id": post["id"],
                "title": post["title"],
                "score": score,
                "text": chunk["text"],
                "source_type": chunk["source_type"],
                "comment_id": chunk["comment_id"],
            }
        )
    return results
