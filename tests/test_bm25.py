from rag import bm25


def test_tokenize_strips_particles_and_lowercases():
    tokens = bm25.tokenize("동기화를 OS는")
    assert "동기화" in tokens
    assert "os" in tokens


def test_tokenize_removes_stopwords():
    assert bm25.tokenize("어떻게 알려줘") == []


def test_bm25_prefers_rare_term():
    docs = [
        {"id": "a", "text": "시간 동기화 NTP"},
        {"id": "b", "text": "디버깅 시간 낭비"},
        {"id": "c", "text": "네트워크 정리"},
    ]

    scores = bm25.scores("시간 동기화", docs)

    assert scores["a"] > scores["b"]
    assert scores["c"] == 0


def test_bm25_empty_query_scores_zero():
    docs = [{"id": "a", "text": "시간 동기화"}]
    assert bm25.scores("어떻게 알려줘", docs) == {"a": 0.0}
