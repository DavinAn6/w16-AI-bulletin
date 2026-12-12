"""검색 평가 보조. 순수 함수라 테스트할 수 있게 분리한다."""


def sweep(rows, thresholds):
    """rows: [{"expected": str|None, "max_score": float}]"""
    out = []
    for threshold in thresholds:
        false_refusal = sum(
            1 for r in rows if r["expected"] and r["max_score"] < threshold
        )
        false_answer = sum(
            1 for r in rows if not r["expected"] and r["max_score"] >= threshold
        )
        out.append(
            {
                "threshold": threshold,
                "false_refusal": false_refusal,
                "false_answer": false_answer,
            }
        )
    return out
