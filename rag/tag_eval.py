"""태그 품질 eval: 핵심 태그 coverage, acceptable precision, must_not."""

from tags import normalize_tags


def evaluate_tags(case, result):
    tags = normalize_tags(result.get("tags") or [])
    expected = set(normalize_tags(case.get("expected_tags") or []))
    acceptable = set(normalize_tags(case.get("acceptable_tags") or [])) | expected
    must_not = set(normalize_tags(case.get("must_not") or []))

    tag_set = set(tags)
    hits = sorted(tag_set & expected)
    forbidden = sorted(tag_set & must_not)
    coverage = len(hits) / len(expected) if expected else 0.0
    precision = len(tag_set & acceptable) / len(tag_set) if tag_set else 0.0

    return {
        "tags": tags,
        "expected_hits": hits,
        "coverage": round(coverage, 3),
        "precision": round(precision, 3),
        "must_not_hits": forbidden,
        "source": result.get("source", "unknown"),
    }


def summarize(rows):
    total = len(rows)
    return {
        "cases": total,
        "full": sum(1 for row in rows if row["coverage"] >= 1.0),
        "avg_coverage": round(
            sum(row["coverage"] for row in rows) / total, 3
        )
        if total
        else 0.0,
        "avg_precision": round(
            sum(row["precision"] for row in rows) / total, 3
        )
        if total
        else 0.0,
        "must_not_violations": sum(
            len(row["must_not_hits"]) for row in rows
        ),
        "llm": sum(1 for row in rows if row.get("source") == "llm"),
        "fallback": sum(1 for row in rows if row.get("source") == "fallback"),
    }
