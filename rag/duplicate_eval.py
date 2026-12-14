"""Duplicate 판정 평가: 점수 분포와 threshold sweep."""

import json
from statistics import median


def load_pairs(path):
    return json.loads(path.read_text(encoding="utf-8"))


def score_pair(pair, *, k=3, search_fn):
    text = f"{pair['query_title']}\n{pair['query_body']}".strip()
    results = search_fn(text, k=k)
    scores = [result["score"] for result in results]
    top_title = results[0]["title"] if results else None
    expected = pair.get("expected_post")
    expected_hit = bool(expected) and any(
        result["title"] == expected for result in results
    )
    return {
        "id": pair["id"],
        "label": pair["label"],
        "max_score": round(max(scores, default=0.0), 4),
        "top_title": top_title,
        "expected_hit": expected_hit,
        "scores": [round(score, 4) for score in scores],
    }


def summarize(rows):
    by_label = {}
    for row in rows:
        by_label.setdefault(row["label"], []).append(row["max_score"])

    summary = {}
    for label in ("duplicate", "similar", "none"):
        values = by_label.get(label, [])
        summary[label] = {
            "n": len(values),
            "min": round(min(values), 4) if values else None,
            "median": round(median(values), 4) if values else None,
            "max": round(max(values), 4) if values else None,
        }
    return summary


def sweep(rows, thresholds):
    duplicate = [row for row in rows if row["label"] == "duplicate"]
    similar = [row for row in rows if row["label"] == "similar"]
    none = [row for row in rows if row["label"] == "none"]
    non_duplicate = similar + none

    results = []
    for threshold in thresholds:
        true_positive = sum(row["max_score"] >= threshold for row in duplicate)
        false_positive = sum(row["max_score"] >= threshold for row in non_duplicate)
        false_negative = len(duplicate) - true_positive

        precision = (
            true_positive / (true_positive + false_positive)
            if true_positive + false_positive
            else 0.0
        )
        recall = true_positive / len(duplicate) if duplicate else 0.0
        f1 = (
            2 * precision * recall / (precision + recall)
            if precision + recall
            else 0.0
        )

        results.append(
            {
                "threshold": round(threshold, 2),
                "tp": true_positive,
                "fp": false_positive,
                "fn": false_negative,
                "precision": round(precision, 3),
                "recall": round(recall, 3),
                "f1": round(f1, 3),
                "similar_fp": sum(row["max_score"] >= threshold for row in similar),
                "none_fp": sum(row["max_score"] >= threshold for row in none),
            }
        )
    return results
