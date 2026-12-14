"""Duplicate eval 집계와 sweep."""

from rag import duplicate_eval


def row(label, score, hit=False):
    return {
        "id": f"{label}-{score}",
        "label": label,
        "max_score": score,
        "top_title": "top",
        "expected_hit": hit,
        "scores": [score],
    }


def test_summarize_by_label():
    summary = duplicate_eval.summarize(
        [row("duplicate", 0.75), row("duplicate", 0.85), row("none", 0.5)]
    )

    assert summary["duplicate"] == {
        "n": 2,
        "min": 0.75,
        "median": 0.8,
        "max": 0.85,
    }
    assert summary["similar"]["n"] == 0


def test_sweep_counts_duplicate_and_false_positives():
    rows = [
        row("duplicate", 0.85),
        row("duplicate", 0.75),
        row("similar", 0.82),
        row("none", 0.5),
    ]

    at_80 = duplicate_eval.sweep(rows, [0.80])[0]
    assert at_80 == {
        "threshold": 0.8,
        "tp": 1,
        "fp": 1,
        "fn": 1,
        "precision": 0.5,
        "recall": 0.5,
        "f1": 0.5,
        "similar_fp": 1,
        "none_fp": 0,
    }

    at_90 = duplicate_eval.sweep(rows, [0.90])[0]
    assert at_90["tp"] == 0
    assert at_90["fp"] == 0
    assert at_90["fn"] == 2


def test_score_pair_marks_expected_hit():
    pair = {
        "id": "dup-1",
        "label": "duplicate",
        "query_title": "제목",
        "query_body": "본문",
        "expected_post": "A",
    }

    def fake_search(text, k):
        return [
            {"title": "A", "score": 0.9},
            {"title": "B", "score": 0.8},
        ]

    scored = duplicate_eval.score_pair(pair, search_fn=fake_search)

    assert scored["max_score"] == 0.9
    assert scored["top_title"] == "A"
    assert scored["expected_hit"] is True
