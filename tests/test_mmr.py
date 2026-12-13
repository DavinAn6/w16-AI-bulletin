"""MMR 청크 선택과 청크 후보 검색."""

import llm
import repo
from rag import packaging, retriever


def candidate(post_id, title, score, text, index, vector):
    return {
        "post_id": post_id,
        "title": title,
        "score": score,
        "text": text,
        "chunk_index": index,
        "source_type": "post",
        "comment_id": None,
        "vector": vector,
    }


def test_mmr_prefers_diverse_chunk():
    candidates = [
        candidate("A", "A", 0.90, "a1", 0, [1.0, 0.0]),
        candidate("A", "A", 0.89, "a2", 1, [0.99, 0.01]),
        candidate("B", "B", 0.80, "b1", 0, [0.0, 1.0]),
    ]

    packaged = packaging.package_mmr(candidates, k=2, lam=0.7, budget=2500)

    assert [p["post_id"] for p in packaged] == ["A", "B"]
    assert [c["text"] for p in packaged for c in p["chunks"]] == ["a1", "b1"]


def test_mmr_groups_same_post_and_sorts_chunks():
    candidates = [
        candidate("A", "A", 0.90, "a2", 1, [1.0, 0.0]),
        candidate("A", "A", 0.89, "a1", 0, [0.0, 1.0]),
    ]

    packaged = packaging.package_mmr(candidates, k=2, lam=0.7, budget=2500)

    assert len(packaged) == 1
    assert [c["text"] for c in packaged[0]["chunks"]] == ["a1", "a2"]


def test_mmr_respects_budget():
    candidates = [
        candidate("A", "A", 0.9, "x" * 900, 0, [1.0, 0.0]),
        candidate("B", "B", 0.8, "y" * 900, 0, [0.0, 1.0]),
    ]

    packaged = packaging.package_mmr(candidates, k=2, lam=0.7, budget=1000)

    assert sum(len(c["text"]) for p in packaged for c in p["chunks"]) <= 1000


def test_search_chunks_returns_vectors(db, monkeypatch):
    post = repo.create_post(title="A", body="본문", author="a", tags=[])
    repo.replace_chunks(
        post["id"],
        [
            {
                "text": "a1",
                "embedding": [1.0, 0.0],
                "model": "test",
                "source_type": "post",
            },
            {
                "text": "a2",
                "embedding": [0.0, 1.0],
                "model": "test",
                "source_type": "post",
            },
        ],
    )
    monkeypatch.setattr(llm, "embed", lambda texts: [[1.0, 0.0] for _ in texts])

    result = retriever.search_chunks("q", k=2)

    assert result["query_vec"] == [1.0, 0.0]
    assert result["chunks"][0]["text"] == "a1"
    assert result["chunks"][0]["chunk_index"] == 0
    assert result["chunks"][0]["vector"] == [1.0, 0.0]
