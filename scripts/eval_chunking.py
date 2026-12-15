"""청킹 전략 비교 실험.

    .venv/bin/python scripts/eval_chunking.py

같은 seed/게시글, 같은 임베딩 모델, 같은 검색·평가셋으로 청킹 전략만 바꿔 비교한다.
실험용 임시 SQLite DB를 쓰므로 board.db는 바뀌지 않는다.

전략:
- fixed: 500자 고정 + 100자 overlap
- sentence: 현재 운영 (target 500, max 700, 문장 1개 overlap)
- semantic: 문장 임베딩 유사도 < threshold에서 분할 (threshold 0.50 / 0.60)
- hierarchical: parent 1500/2000 + child 300/500, child 검색 후 parent 확장
"""

import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
import llm  # noqa: E402
import repo  # noqa: E402
from rag import retriever  # noqa: E402
from rag.chunker import chunk_text  # noqa: E402
from rag.chunkers import (  # noqa: E402
    fixed_chunks,
    hierarchical_chunks,
    semantic_chunks,
)
from rag.document import build_comment_text, build_post_text  # noqa: E402
from seed.load import shift_posts  # noqa: E402

SEED = Path("seed/posts.json")
EXISTING_QUESTIONS = Path("eval/questions.json")
LONG_QUESTIONS = Path("eval/chunking_questions.json")

STRATEGIES = [
    {"name": "fixed_500_100", "kind": "fixed"},
    {"name": "sentence_500_700_1", "kind": "sentence"},
    {"name": "semantic_050", "kind": "semantic", "threshold": 0.50},
    {"name": "semantic_060", "kind": "semantic", "threshold": 0.60},
    {"name": "hierarchical_p1500_c300", "kind": "hierarchical"},
]


def _split(strategy, text, embed_fn):
    kind = strategy["kind"]
    if kind == "fixed":
        chunks = fixed_chunks(text, size=500, overlap=100)
        return {"chunks": chunks, "parents": None, "parent_indices": None}
    if kind == "sentence":
        chunks = chunk_text(text, target=500, max_len=700, overlap=1)
        return {"chunks": chunks, "parents": None, "parent_indices": None}
    if kind == "semantic":
        chunks = semantic_chunks(
            text,
            target=500,
            max_len=700,
            min_size=180,
            threshold=strategy["threshold"],
            overlap=1,
            embed_fn=embed_fn,
        )
        return {"chunks": chunks, "parents": None, "parent_indices": None}
    result = hierarchical_chunks(
        text,
        child_target=300,
        child_max=500,
        child_overlap=1,
        parent_target=1500,
        parent_max=2000,
    )
    return {
        "chunks": [child["text"] for child in result["children"]],
        "parents": result["parents"],
        "parent_indices": [child["parent_index"] for child in result["children"]],
    }


def build_index(strategy, posts):
    repo.reset_all()
    parent_map = {}
    chunk_ms = 0.0
    index_started = time.perf_counter()

    for seed_post in posts:
        post_id = repo.insert_seed_post(seed_post)
        post = repo.get_post(post_id)
        texts = []
        comment_ids = []

        def add_text(text, comment_id=None):
            nonlocal chunk_ms
            started = time.perf_counter()
            split = _split(strategy, text, llm.embed)
            chunk_ms += (time.perf_counter() - started) * 1000
            for index, child_text in enumerate(split["chunks"]):
                if split["parents"] is not None:
                    parent = split["parents"][split["parent_indices"][index]]
                    parent_map[(post_id, len(texts))] = parent
                texts.append(child_text)
                comment_ids.append(comment_id)

        add_text(build_post_text(post))
        for comment in post.get("comments") or []:
            comment_text = build_comment_text(post, comment)
            if comment_text is not None:
                add_text(comment_text, comment["id"])

        if not texts:
            continue
        vectors = llm.embed(texts)
        chunks = []
        for text, vector, comment_id in zip(texts, vectors, comment_ids):
            chunks.append(
                {
                    "text": text,
                    "embedding": vector,
                    "model": config.EMBED_MODEL,
                    "source_type": "comment" if comment_id else "post",
                    "comment_id": comment_id,
                }
            )
        repo.replace_chunks(post_id, chunks)

    index_ms = (time.perf_counter() - index_started) * 1000
    stored = repo.all_chunks()
    lengths = [len(chunk["text"]) for chunk in stored]
    clean = sum(
        1
        for chunk in stored
        if chunk["text"].rstrip().endswith((".", "!", "?"))
    )
    return {
        "parent_map": parent_map,
        "chunks": len(stored),
        "avg_chars": sum(lengths) / len(lengths) if lengths else 0.0,
        "min_chars": min(lengths) if lengths else 0,
        "max_chars": max(lengths) if lengths else 0,
        "clean_end": clean / len(stored) if stored else 0.0,
        "chunk_ms": chunk_ms,
        "index_ms": index_ms,
    }


def evaluate_existing(cases):
    answerable = [case for case in cases if case.get("expected") and case.get("label") == "answerable"]
    related = [case for case in cases if case.get("label") == "related"]
    unrelated = [case for case in cases if case.get("label") == "unrelated"]

    hit1 = hit3 = related_hit3 = 0
    unrelated_scores = []
    for case in cases:
        results = retriever.search(case["question"], k=3)
        titles = [result["title"] for result in results]
        expected = case.get("expected")
        if case in answerable:
            hit1 += bool(titles) and expected in titles[0]
            hit3 += any(expected in title for title in titles)
        elif case in related:
            related_hit3 += any(expected in title for title in titles)
        elif case in unrelated:
            unrelated_scores.append(
                max((result["score"] for result in results), default=0.0)
            )

    return {
        "answerable": len(answerable),
        "hit1": hit1,
        "hit3": hit3,
        "related": len(related),
        "related_hit3": related_hit3,
        "unrelated": len(unrelated),
        "unrelated_max": max(unrelated_scores, default=0.0),
        "false_answer": sum(
            score >= config.MIN_SIMILARITY for score in unrelated_scores
        ),
    }


def _context(results, parent_map, budget):
    parts = []
    seen = set()
    total = 0
    for result in results:
        key = (result["post_id"], result["chunk_index"])
        text = parent_map.get(key, result["text"]) if parent_map else result["text"]
        dedupe_key = (result["post_id"], text)
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        remaining = budget - total
        if remaining <= 0:
            break
        piece = text[:remaining]
        parts.append(piece)
        total += len(piece)
    return "\n\n".join(parts)


def evaluate_long(cases, parent_map):
    metrics = {
        "cases": len(cases),
        "chunk_hit1": 0,
        "chunk_hit3": 0,
        "context_hit3": 0,
        "post_hit1": 0,
        "post_hit3": 0,
        "context_chars": 0,
    }
    misses = []
    for index, case in enumerate(cases, 1):
        results = retriever.search_chunks(case["question"], k=5)["chunks"]
        title = case["title"]
        phrase = case["phrase"]

        def chunk_hit(result):
            return result["title"] == title and phrase in result["text"]

        chunk_hit1 = bool(results) and chunk_hit(results[0])
        chunk_hit3 = any(chunk_hit(result) for result in results[:3])
        context = _context(results[:3], parent_map, config.RAG_BUDGET)
        context_hit3 = phrase in context

        post_results = retriever.search(case["question"], k=3)
        post_hit1 = bool(post_results) and post_results[0]["title"] == title
        post_hit3 = any(result["title"] == title for result in post_results)

        metrics["chunk_hit1"] += chunk_hit1
        metrics["chunk_hit3"] += chunk_hit3
        metrics["context_hit3"] += context_hit3
        metrics["post_hit1"] += post_hit1
        metrics["post_hit3"] += post_hit3
        metrics["context_chars"] += len(context)

        if not chunk_hit3:
            misses.append(
                {
                    "index": index,
                    "question": case["question"],
                    "chunk_hit1": chunk_hit1,
                    "chunk_hit3": chunk_hit3,
                    "context_hit3": context_hit3,
                }
            )

    metrics["context_chars"] = (
        metrics["context_chars"] / len(cases) if cases else 0.0
    )
    metrics["misses"] = misses
    return metrics


def main():
    posts = shift_posts(json.loads(SEED.read_text(encoding="utf-8")))
    existing = json.loads(EXISTING_QUESTIONS.read_text(encoding="utf-8"))
    long_cases = json.loads(LONG_QUESTIONS.read_text(encoding="utf-8"))
    rows = []

    with tempfile.TemporaryDirectory() as tmp:
        config.DB_PATH = str(Path(tmp) / "chunking.db")
        repo.init_db()

        for strategy in STRATEGIES:
            started = time.perf_counter()
            stats = build_index(strategy, posts)
            existing_metrics = evaluate_existing(existing)
            long_metrics = evaluate_long(long_cases, stats["parent_map"])
            elapsed = time.perf_counter() - started
            rows.append(
                {
                    "name": strategy["name"],
                    **stats,
                    **existing_metrics,
                    **long_metrics,
                    "total_ms": elapsed * 1000,
                }
            )
            print(
                f"[{strategy['name']}] chunks={stats['chunks']} "
                f"chunk@3={long_metrics['chunk_hit3']}/{long_metrics['cases']} "
                f"context@3={long_metrics['context_hit3']}/{long_metrics['cases']} "
                f"({elapsed:.1f}s)",
                file=sys.stderr,
            )

    print()
    print(
        "| strategy | chunks | avg | max | clean_end | chunk_ms | index_ms "
        "| ans hit@1 | ans hit@3 | unrel max | false_ans "
        "| long chunk@1 | long chunk@3 | long context@3 | long post@1 | long post@3 |"
    )
    print(
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"
    )
    for row in rows:
        print(
            f"| {row['name']} | {row['chunks']} | {row['avg_chars']:.0f} "
            f"| {row['max_chars']} | {row['clean_end'] * 100:.0f}% "
            f"| {row['chunk_ms']:.0f} | {row['index_ms']:.0f} "
            f"| {row['hit1']}/{row['answerable']} | {row['hit3']}/{row['answerable']} "
            f"| {row['unrelated_max']:.3f} | {row['false_answer']}/{row['unrelated']} "
            f"| {row['chunk_hit1']}/{row['cases']} | {row['chunk_hit3']}/{row['cases']} "
            f"| {row['context_hit3']}/{row['cases']} "
            f"| {row['post_hit1']}/{row['cases']} | {row['post_hit3']}/{row['cases']} |"
        )

    print()
    for row in rows:
        misses = row["misses"]
        if not misses:
            continue
        print(f"### {row['name']} long chunk@3 misses")
        for miss in misses:
            print(
                f"  - #{miss['index']}: chunk@1={miss['chunk_hit1']} "
                f"context@3={miss['context_hit3']} | {miss['question']}"
            )


if __name__ == "__main__":
    main()
