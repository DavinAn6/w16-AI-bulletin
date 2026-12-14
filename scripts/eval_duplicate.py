"""Duplicate 판정 점수 분포와 threshold sweep."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import repo  # noqa: E402
from rag import duplicate_eval, retriever  # noqa: E402

PAIRS_PATH = Path(__file__).resolve().parent.parent / "eval/duplicate_pairs.json"
THRESHOLDS = [round(0.70 + index * 0.01, 2) for index in range(26)]


def _print_distribution(summary):
    print("=== score distribution ===")
    print("| label | n | min | median | max |")
    print("|---|---|---|---|---|")
    for label in ("duplicate", "similar", "none"):
        item = summary[label]
        print(
            f"| {label} | {item['n']} | {item['min']} | "
            f"{item['median']} | {item['max']} |"
        )


def _print_sweep(rows):
    print("\n=== threshold sweep ===")
    print("| threshold | tp | fp | fn | precision | recall | f1 | similar_fp | none_fp |")
    print("|---|---|---|---|---|---|---|---|---|")
    for item in duplicate_eval.sweep(rows, THRESHOLDS):
        print(
            f"| {item['threshold']:.2f} | {item['tp']} | {item['fp']} | "
            f"{item['fn']} | {item['precision']:.3f} | {item['recall']:.3f} | "
            f"{item['f1']:.3f} | {item['similar_fp']} | {item['none_fp']} |"
        )


def _print_hits(rows):
    duplicate = [row for row in rows if row["label"] == "duplicate"]
    similar = [row for row in rows if row["label"] == "similar"]
    print("\n=== expected_post hit@3 ===")
    print(
        f"duplicate: {sum(row['expected_hit'] for row in duplicate)}/"
        f"{len(duplicate)} | similar: {sum(row['expected_hit'] for row in similar)}/"
        f"{len(similar)}"
    )

    for threshold in (0.80, 0.85, 0.90):
        misses = [
            row
            for row in duplicate
            if row["max_score"] < threshold
        ]
        print(f"\n=== duplicate misses below {threshold:.2f}: {len(misses)} ===")
        for row in misses:
            print(
                f"{row['id']} | {row['max_score']:.4f} | "
                f"top={row['top_title']} | expected_hit={row['expected_hit']}"
            )


def main():
    repo.init_db()
    pairs = duplicate_eval.load_pairs(PAIRS_PATH)
    rows = [
        duplicate_eval.score_pair(pair, search_fn=retriever.search)
        for pair in pairs
    ]

    _print_distribution(duplicate_eval.summarize(rows))
    _print_hits(rows)
    _print_sweep(rows)


if __name__ == "__main__":
    main()
