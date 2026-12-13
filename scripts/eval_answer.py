"""답변 eval: 출처·거절·키포인트를 결정적으로 검사한다.

    .venv/bin/python scripts/eval_answer.py

의미적 완전성은 사람이 최종 리뷰한다. 이 스크립트는 리뷰가 필요한 케이스를 표시한다.
"""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rag import answer, answer_eval, retriever  # noqa: E402

QUESTIONS = Path("eval/answer_questions.json")


def _mark(value):
    if value is None:
        return "-"
    return "OK" if value else "FAIL"


def main():
    cases = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    rows = []

    for case in cases:
        started = time.perf_counter()
        try:
            result = answer.answer_question(case["question"])
        except Exception as exc:  # noqa: BLE001
            print(f"[error] {case['question']}: {exc}")
            continue

        elapsed = time.perf_counter() - started
        contexts = None
        if case.get("use_context"):
            contexts = [
                item["text"] for item in retriever.search(case["question"], k=3)
            ]

        checks = answer_eval.evaluate_case(case, result, contexts)
        rows.append({**case, "result": result, "checks": checks, "elapsed": elapsed})

    print()
    print(
        "| # | 질문 | mode | 출처 | 거절 | 금지어 | 키포인트 | context | 리뷰 | 초 |"
    )
    print("|---|---|---|---|---|---|---|---|---|---|")
    for index, row in enumerate(rows, 1):
        checks = row["checks"]
        include = (
            f"{checks['include_hits']}/{checks['include_total']}"
            if checks["include_total"]
            else "-"
        )
        context = (
            f"{checks['context_hits']}/{checks['context_total']}"
            if checks["context_total"] is not None
            else "-"
        )
        print(
            f"| {index} | {row['question'][:40]} | {row['result']['mode']} "
            f"| {_mark(checks['source_ok'])} | {_mark(checks['refusal_ok'])} "
            f"| {'FAIL' if checks['must_not_hits'] else 'OK'} | {include} "
            f"| {context} | {'리뷰' if checks['needs_review'] else '-'} "
            f"| {row['elapsed']:.1f} |"
        )

    source_fail = sum(r["checks"]["source_ok"] is False for r in rows)
    refusal_fail = sum(r["checks"]["refusal_ok"] is False for r in rows)
    must_not_fail = sum(bool(r["checks"]["must_not_hits"]) for r in rows)
    missing = [r["question"] for r in rows if r["checks"]["missing"]]
    avg = sum(r["elapsed"] for r in rows) / len(rows) if rows else 0

    print()
    print(f"cases: {len(rows)}")
    print(f"source fail: {source_fail} | refusal fail: {refusal_fail} | must_not fail: {must_not_fail}")
    print(f"키포인트 누락(수동 리뷰): {len(missing)}건")
    for question in missing:
        print(f"  - {question}")
    print(f"평균 응답 시간: {avg:.1f}s")


if __name__ == "__main__":
    main()
