"""검색 품질과 임계값을 평가한다.

    .venv/bin/python scripts/eval_retrieval.py

- answerable: 기대 글이 top-1/top-3에 있는지, max_score가 임계값을 넘는지
- related: 관련 경험 글 (답은 아님) — 검색되어야 한다
- unrelated: 무관한 질문 — 임계값 아래여야 한다
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rag import retriever  # noqa: E402
from rag.eval import sweep  # noqa: E402

THRESHOLDS = [0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60]


def main():
    data = json.loads(Path("eval/questions.json").read_text(encoding="utf-8"))

    rows = []
    for item in data:
        results = retriever.search(item["question"], k=3)
        titles = [r["title"] for r in results]
        max_score = max((r["score"] for r in results), default=0.0)
        expected = item.get("expected")
        avoid = item.get("avoid")
        label = item.get("label") or ("answerable" if expected else "unrelated")
        hit1 = bool(expected) and bool(titles) and expected in titles[0]
        hit3 = bool(expected) and any(expected in t for t in titles)
        avoid_hit = bool(avoid) and any(avoid in t for t in titles)
        rows.append(
            {
                "question": item["question"],
                "split": item.get("split", "tune"),
                "label": label,
                "expected": expected,
                "avoid": avoid,
                "max_score": max_score,
                "titles": titles,
                "hit1": hit1,
                "hit3": hit3,
                "avoid_hit": avoid_hit,
            }
        )

    print("질문별 결과")
    for r in rows:
        if r["expected"]:
            mark = "hit@1" if r["hit1"] else ("hit@3" if r["hit3"] else "miss ")
        else:
            mark = "     "
        print(
            f"  [{r['split']:7s}][{r['label']:10s}] "
            f"{r['max_score']:.3f} {mark} | {r['question']}"
        )
        if r["avoid_hit"]:
            print(f"        ⚠ 오탐 포함: {r['avoid']}")
        if r["expected"] and not r["hit3"]:
            print(f"        기대: {r['expected']} / 실제: {r['titles']}")

    for split in ("tune", "heldout"):
        subset = [r for r in rows if r["split"] == split]
        if not subset:
            continue
        answerable = [r for r in subset if r["label"] == "answerable"]
        related = [r for r in subset if r["label"] == "related"]
        unrelated = [r for r in subset if r["label"] == "unrelated"]

        print()
        print(f"=== {split} ===")
        print(
            f"answerable {len(answerable)}개 | hit@1 {sum(r['hit1'] for r in answerable)} "
            f"| hit@3 {sum(r['hit3'] for r in answerable)}"
        )
        print(
            f"related {len(related)}개 | hit@3 {sum(r['hit3'] for r in related)} "
            f"| 최고 점수 {max((r['max_score'] for r in related), default=0):.3f}"
        )
        if unrelated:
            print(
                f"unrelated {len(unrelated)}개 | max_score "
                f"{min(r['max_score'] for r in unrelated):.3f} ~ "
                f"{max(r['max_score'] for r in unrelated):.3f}"
            )
        print(f"오탐(avoid) 포함: {sum(r['avoid_hit'] for r in subset)}건")

        print()
        print("threshold  false_refusal  false_answer  related_retrieved")
        for s in sweep(subset, THRESHOLDS):
            print(
                f"  {s['threshold']:.2f}      {s['false_refusal']:2d}             "
                f"{s['false_answer']:2d}            {s['related_retrieved']:2d}"
            )


if __name__ == "__main__":
    main()
