from rag.eval import sweep


def test_sweep_counts_errors():
    rows = [
        {"expected": "A", "max_score": 0.30},
        {"expected": "A", "max_score": 0.60},
        {"expected": None, "max_score": 0.40},
        {"expected": None, "max_score": 0.70},
    ]

    out = sweep(rows, [0.35, 0.50])

    assert out[0] == {"threshold": 0.35, "false_refusal": 1, "false_answer": 2}
    assert out[1] == {"threshold": 0.50, "false_refusal": 1, "false_answer": 1}
