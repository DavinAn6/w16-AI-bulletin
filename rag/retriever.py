"""질문과 가까운 청크를 찾는다.

Dense(임베딩 코사인)와 BM25(키워드)를 RRF로 융합하고,
글 단위로 대표 청크 1개씩 반환한다.
"""

import json

import config
import llm
import repo
from rag import bm25

RRF_K = 60


def _dot(a, b):
    # 임베딩은 L2 정규화되어 있으므로 내적 = 코사인
    return sum(x * y for x, y in zip(a, b))


def _dense_ranking(qvec, chunks):
    scored = []
    for chunk in chunks:
        raw = chunk.get("embedding")
        if not raw:
            continue
        scored.append((_dot(qvec, json.loads(raw)), chunk["id"]))
    scored.sort(key=lambda pair: -pair[0])
    return {chunk_id: rank + 1 for rank, (_, chunk_id) in enumerate(scored)}


def _bm25_ranking(question, chunks):
    docs = [{"id": c["id"], "text": c["text"]} for c in chunks]
    scored = bm25.scores(question, docs)
    ranked = sorted(
        ((score, chunk_id) for chunk_id, score in scored.items() if score > 0),
        key=lambda pair: -pair[0],
    )
    return {chunk_id: (rank + 1, score) for rank, (score, chunk_id) in enumerate(ranked)}


def search(question, *, k=None, embed_fn=None):
    k = k or config.TOP_K
    embed_fn = embed_fn or llm.embed
    qvec = embed_fn([question])[0]

    chunks = repo.all_chunks()
    if not chunks:
        return []

    dense_rank = _dense_ranking(qvec, chunks)
    bm25_rank = _bm25_ranking(question, chunks)
    chunk_by_id = {c["id"]: c for c in chunks}

    # 청크별 RRF → 글 단위 대표 청크
    best = {}
    for chunk in chunks:
        chunk_id = chunk["id"]
        if chunk_id not in dense_rank:
            continue
        rrf = 1 / (RRF_K + dense_rank[chunk_id])
        if chunk_id in bm25_rank:
            rrf += 1 / (RRF_K + bm25_rank[chunk_id][0])
        previous = best.get(chunk["post_id"])
        if previous is None or rrf > previous[0]:
            best[chunk["post_id"]] = (rrf, chunk)

    # 글별 dense 최고 점수(임계값용)와 bm25 최고 점수
    dense_by_post = {}
    for chunk in chunks:
        raw = chunk.get("embedding")
        if not raw:
            continue
        dense = _dot(qvec, json.loads(raw))
        if dense > dense_by_post.get(chunk["post_id"], -1.0):
            dense_by_post[chunk["post_id"]] = dense

    bm25_by_post = {}
    for chunk_id, (_, score) in bm25_rank.items():
        post_id = chunk_by_id[chunk_id]["post_id"]
        if score > bm25_by_post.get(post_id, 0.0):
            bm25_by_post[post_id] = score

    ranked = sorted(best.items(), key=lambda item: -item[1][0])[:k]

    results = []
    for post_id, (rrf, chunk) in ranked:
        post = repo.get_post(post_id)
        if post is None:
            continue
        dense = round(dense_by_post.get(post_id, 0.0), 4)
        results.append(
            {
                "post_id": post["id"],
                "title": post["title"],
                "score": dense,
                "dense": dense,
                "bm25": round(bm25_by_post.get(post_id, 0.0), 4),
                "rrf": round(rrf, 6),
                "text": chunk["text"],
                "source_type": chunk["source_type"],
                "comment_id": chunk["comment_id"],
            }
        )
    return results
