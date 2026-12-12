"""검색 품질과 임계값을 평가한다.

    .venv/bin/python scripts/eval_retrieval.py

- answerable 10개: 기대 글이 top-1/top-3에 있는지
- unanswerable 10개: max_score 분포
- threshold별 false refusal / false answer
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import repo  # noqa: E402,F401  (DB 초기화 확인용)
from rag import retriever  # noqa: E402
from rag.eval import sweep  # noqa: E402

THRESHOLDS = [0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60]


def main():
    data = json.loads(Path("eval/questions.json").read_text(encoding="utf-8"))

    rows = []
    for item in data:
        results = retriever.search(item["question"], k=3)
        titles = [r["title"] for r in results]
        max_score = results[0]["score"] if results else 0.0
        expected = item.get("expected")
        hit1 = bool(expected) and bool(titles) and expected in titles[0]
        hit3 = bool(expected) and any(expected in t for t in titles)
        rows.append(
            {
                "question": item["question"],
                "expected": expected,
                "max_score": max_score,
                "titles": titles,
                "hit1": hit1,
                "hit3": hit3,
            }
        )

    print("질문별 결과")
    for r in rows:
        if r["expected"]:
            mark = "hit@1" if r["hit1"] else ("hit@3" if r["hit3"] else "miss ")
        else:
            mark = "     "
        print(f"  {r['max_score']:.3f} {mark} | {r['question']}")
        if r["expected"] and not r["hit3"]:
            print(f"        기대: {r['expected']} / 실제: {r['titles']}")

    answerable = [r for r in rows if r["expected"]]
    unanswerable = [r for r in rows if not r["expected"]]
    print()
    print(
        f"answerable {len(answerable)}개 | hit@1 {sum(r['hit1'] for r in answerable)} "
        f"| hit@3 {sum(r['hit3'] for r in answerable)}"
    )
    print(
        f"unanswerable max_score: {min(r['max_score'] for r in unanswerable):.3f} "
        f"~ {max(r['max_score'] for r in unanswerable):.3f}"
    )

    print()
    print("threshold  false_refusal  false_answer")
    for s in sweep(rows, THRESHOLDS):
        print(f"  {s['threshold']:.2f}      {s['false_refusal']:2d}             {s['false_answer']:2d}")


if __name__ == "__main__":
    main()
