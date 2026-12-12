"""검색 평가 보조. 순수 함수라 테스트할 수 있게 분리한다."""


def sweep(rows, thresholds):
    """rows: [{"label": "answerable"|"related"|"unrelated", "max_score": float}]"""
    out = []
    for threshold in thresholds:
        false_refusal = sum(
            1
            for r in rows
            if r["label"] == "answerable" and r["max_score"] < threshold
        )
        false_answer = sum(
            1
            for r in rows
            if r["label"] == "unrelated" and r["max_score"] >= threshold
        )
        related_retrieved = sum(
            1
            for r in rows
            if r["label"] == "related" and r["max_score"] >= threshold
        )
        out.append(
            {
                "threshold": threshold,
                "false_refusal": false_refusal,
                "false_answer": false_answer,
                "related_retrieved": related_retrieved,
            }
        )
    return out
