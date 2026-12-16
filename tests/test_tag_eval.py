"""Tag quality evaluation metrics."""

from rag.tag_eval import evaluate_tags, summarize


def test_evaluate_tags_normalizes_aliases_and_scores():
    case = {
        "expected_tags": ["embedding", "rag"],
        "acceptable_tags": ["embedding", "rag", "retrieval"],
        "must_not": ["network"],
    }
    result = {
        "tags": ["임베딩", "RAG", "network", "database"],
        "source": "llm",
    }

    row = evaluate_tags(case, result)

    assert row["tags"] == ["embedding", "rag", "network", "database"]
    assert row["expected_hits"] == ["embedding", "rag"]
    assert row["coverage"] == 1.0
    assert row["precision"] == 0.5
    assert row["must_not_hits"] == ["network"]
    assert row["source"] == "llm"


def test_summarize_tag_eval():
    rows = [
        {
            "coverage": 1.0,
            "precision": 0.5,
            "must_not_hits": [],
            "source": "llm",
        },
        {
            "coverage": 0.5,
            "precision": 1.0,
            "must_not_hits": ["network"],
            "source": "fallback",
        },
    ]

    summary = summarize(rows)

    assert summary["cases"] == 2
    assert summary["full"] == 1
    assert summary["avg_coverage"] == 0.75
    assert summary["avg_precision"] == 0.75
    assert summary["must_not_violations"] == 1
    assert summary["llm"] == 1
    assert summary["fallback"] == 1
