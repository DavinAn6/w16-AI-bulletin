"""태그 품질 eval: suggest_tags를 실제 모델로 확인한다.

    .venv/bin/python scripts/eval_tag.py

각 seed 글의 제목·본문으로 suggest_tags를 호출하고,
expected_tags(coverage) / acceptable_tags(precision) / must_not 위반을 계산한다.
"""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import repo  # noqa: E402
from rag import tag_eval  # noqa: E402
from tools import registry  # noqa: E402

CASES = Path("eval/tag_questions.json")


def main():
    repo.init_db()
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    posts = {post["title"]: post for post in repo.list_posts(limit=1000)}
    rows = []

    for case in cases:
        post = posts.get(case["title"])
        if post is None:
            print(f"[missing] {case['title']}")
            continue

        started = time.perf_counter()
        result = registry.run(
            "suggest_tags",
            {"title": post["title"], "body": post["body"], "limit": 5},
        )
        elapsed = time.perf_counter() - started
        if not result["ok"]:
            print(f"[error] {case['title']}: {result['error']}")
            continue

        row = tag_eval.evaluate_tags(case, result["result"])
        rows.append(row)
        tags = ", ".join(row["tags"])
        print(
            f"[cov {row['coverage']:.2f} | prec {row['precision']:.2f} "
            f"| {row['source']}] {case['title'][:36]} -> {tags} "
            f"({elapsed:.1f}s)"
        )
        if row["must_not_hits"]:
            print(f"  must_not: {row['must_not_hits']}")

    summary = tag_eval.summarize(rows)
    print()
    print(
        f"cases: {summary['cases']} | full coverage: {summary['full']}/{summary['cases']}"
    )
    print(
        f"avg coverage: {summary['avg_coverage']:.3f} | "
        f"avg precision: {summary['avg_precision']:.3f} | "
        f"must_not violations: {summary['must_not_violations']}"
    )
    print(
        f"source: llm {summary['llm']} | fallback {summary['fallback']}"
    )


if __name__ == "__main__":
    main()
