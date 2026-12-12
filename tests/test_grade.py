import config
from rag import grade


def test_parse_direct_and_case():
    assert grade._parse('{"direct": [1], "case": [2]}', 3) == ([1], [2])


def test_parse_fences():
    assert grade._parse('```json\n{"direct": [2], "case": []}\n```', 3) == ([2], [])


def test_parse_invalid_falls_back_to_all_direct():
    assert grade._parse("모르겠습니다", 3) == ([1, 2, 3], [])


def test_parse_filters_out_of_range_and_overlap():
    assert grade._parse('{"direct": [1, 9], "case": [1, 2]}', 3) == ([1], [2])


def test_parse_reference_labels():
    assert grade._parse('{"direct": ["참고 1"], "case": ["참고 2"]}', 3) == ([1], [2])


def test_parse_empty_classification_is_no_direct():
    assert grade._parse('{"direct": [], "case": []}', 3) == ([], [])


def test_plan_marker_is_demoted():
    results = [
        {"title": "정답", "text": "NTP와 UTC로 맞춘다"},
        {"title": "사례", "text": "UTC를 검토 중이며 개선할 계획입니다"},
    ]
    direct, case = grade._demote_plans([1, 2], [], results)
    assert direct == [1]
    assert case == [2]


def test_enabled_on(monkeypatch):
    monkeypatch.setattr(config, "RAG_GRADE", "on")
    assert grade.enabled() is True


def test_enabled_off(monkeypatch):
    monkeypatch.setattr(config, "RAG_GRADE", "off")
    assert grade.enabled() is False


def test_enabled_auto_localhost(monkeypatch):
    monkeypatch.setattr(config, "RAG_GRADE", "auto")
    monkeypatch.setattr(config, "LLM_BASE_URL", "http://localhost:11434/v1")
    assert grade.enabled() is True


def test_enabled_auto_remote(monkeypatch):
    monkeypatch.setattr(config, "RAG_GRADE", "auto")
    monkeypatch.setattr(config, "LLM_BASE_URL", "https://api.openai.com/v1")
    assert grade.enabled() is False
