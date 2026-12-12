import repo
from rag import retriever


def add_post(title, text, vec):
    post = repo.create_post(title=title, body=text, author="a", tags=["os"])
    repo.replace_chunks(
        post["id"],
        [{"text": text, "embedding": vec, "model": "test", "source_type": "post"}],
    )
    return post


def test_hybrid_promotes_keyword_match(db):
    # 정답 A: 키워드는 맞지만 dense는 3위
    add_post("프로젝트 회고", "시간 동기화 NTP UTC", [0.9, 0.1])
    # 오탐 B: dense 1위, "동기화" 없음
    add_post("디버깅의 시간 낭비", "디버깅 시간 낭비", [1.0, 0.0])
    add_post("네트워크", "네트워크 정리", [0.99, 0.01])
    add_post("D", "시간 시간 시간", [0.0, 1.0])
    add_post("E", "시간 시간", [0.1, 0.99])

    results = retriever.search(
        "시간 동기화", embed_fn=lambda texts: [[1.0, 0.0] for _ in texts], k=2
    )

    assert results[0]["title"] == "프로젝트 회고"
    assert results[0]["bm25"] > 0
    assert results[0]["rrf"] > 0


def test_hybrid_falls_back_to_dense_without_keyword_match(db):
    add_post("A", "zzz", [1.0, 0.0])
    add_post("B", "yyy", [0.0, 1.0])

    results = retriever.search(
        "질문", embed_fn=lambda texts: [[1.0, 0.0] for _ in texts], k=1
    )

    assert results[0]["title"] == "A"
    assert results[0]["bm25"] == 0
