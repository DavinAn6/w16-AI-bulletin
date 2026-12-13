"""답변 eval 보조 테스트."""

from rag import answer_eval


def test_check_source_for_answerable():
    case = {"label": "answerable", "expected_post": "문맥 교환"}
    result = {"sources": [{"title": "문맥 교환 정리"}], "related": []}

    assert answer_eval.check_source(case, result) is True


def test_check_source_for_related_uses_related():
    case = {"label": "related", "expected_post": "문맥 교환"}
    result = {"sources": [], "related": [{"title": "문맥 교환 정리"}]}

    assert answer_eval.check_source(case, result) is True


def test_check_source_for_unrelated_requires_no_sources():
    case = {"label": "unrelated"}
    assert answer_eval.check_source(case, {"sources": []}) is True
    assert answer_eval.check_source(case, {"sources": [{"title": "x"}]}) is False


def test_check_refusal():
    assert answer_eval.check_refusal(
        {"label": "unrelated"}, {"mode": "insufficient", "sources": []}
    )
    assert not answer_eval.check_refusal(
        {"label": "unrelated"}, {"mode": "answer", "sources": [{"title": "x"}]}
    )
    assert answer_eval.check_refusal(
        {"label": "answerable"}, {"mode": "answer", "sources": []}
    )


def test_count_phrases():
    assert answer_eval.count_phrases("PCB와 TLB", ["PCB", "캐시"]) == (
        1,
        2,
        ["캐시"],
    )


def test_evaluate_case_flags_missing_and_must_not():
    case = {
        "label": "answerable",
        "expected_post": "문맥 교환",
        "must_include": ["PCB", "캐시"],
        "must_not": ["무료"],
    }
    result = {
        "mode": "answer",
        "answer": "PCB는 저장하고 TLB는 무효화된다. 문맥 교환은 무료다.",
        "sources": [{"title": "문맥 교환 정리"}],
        "related": [],
    }

    checks = answer_eval.evaluate_case(case, result, contexts=["PCB만 있음"])

    assert checks["include_hits"] == 1
    assert checks["missing"] == ["캐시"]
    assert checks["must_not_hits"] == ["무료"]
    assert checks["context_hits"] == 1
    assert checks["needs_review"] is True
