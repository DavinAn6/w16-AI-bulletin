from rag.eval import sweep


def test_sweep_counts_errors_by_label():
    rows = [
        {"label": "answerable", "max_score": 0.30},
        {"label": "answerable", "max_score": 0.60},
        {"label": "related", "max_score": 0.58},
        {"label": "unrelated", "max_score": 0.40},
        {"label": "unrelated", "max_score": 0.70},
    ]

    out = sweep(rows, [0.35, 0.55])

    assert out[0] == {
        "threshold": 0.35,
        "false_refusal": 1,
        "false_answer": 2,
        "related_retrieved": 1,
    }
    assert out[1] == {
        "threshold": 0.55,
        "false_refusal": 1,
        "false_answer": 1,
        "related_retrieved": 1,
    }
