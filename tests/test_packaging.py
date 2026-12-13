"""청크 패키징 (adaptive + neighbor window)."""

import config
import repo
from rag import packaging
from rag.answer import build_prompt


def add_post(title, chunks):
    post = repo.create_post(title=title, body="본문", author="a", tags=[])
    repo.replace_chunks(
        post["id"],
        [
            {
                "text": text,
                "embedding": [1.0, 0.0],
                "model": "test",
                "source_type": source_type,
                "comment_id": comment_id,
            }
            for text, source_type, comment_id in chunks
        ],
    )
    return post


def result(post, score, chunk_index, source_type="post", comment_id=None):
    return {
        "post_id": post["id"],
        "title": post["title"],
        "score": score,
        "text": f"best-{chunk_index}",
        "chunk_index": chunk_index,
        "source_type": source_type,
        "comment_id": comment_id,
    }


def test_window_centers_on_best_chunk(db):
    post = add_post(
        "p1",
        [
            ("a", "post", None),
            ("b", "post", None),
            ("c", "post", None),
            ("d", "post", None),
            ("e", "post", None),
        ],
    )
    chunks = repo.chunks_for_post(post["id"])

    window = packaging.window_chunks(
        chunks, best_index=2, source_type="post", comment_id=None, radius=1, max_chunks=3
    )

    assert [c["text"] for c in window] == ["b", "c", "d"]


def test_window_stays_inside_comment(db):
    post = add_post(
        "p1",
        [
            ("post0", "post", None),
            ("comment0", "comment", "c1"),
            ("comment1", "comment", "c1"),
            ("other", "comment", "c2"),
        ],
    )
    chunks = repo.chunks_for_post(post["id"])

    window = packaging.window_chunks(
        chunks,
        best_index=1,
        source_type="comment",
        comment_id="c1",
        radius=1,
        max_chunks=3,
    )

    assert [c["text"] for c in window] == ["comment0", "comment1"]


def test_package_dominant_takes_window(monkeypatch, db):
    monkeypatch.setattr(config, "RAG_PACKAGING", "adaptive")
    p1 = add_post("p1", [(str(i), "post", None) for i in range(5)])
    p2 = add_post("p2", [("x", "post", None)])

    packaged = packaging.package_posts(
        [result(p1, 0.72, 2), result(p2, 0.61, 0)],
        margin=0.05,
        budget=2500,
        max_chunks=3,
        radius=1,
    )

    assert [c["chunk_index"] for c in packaged[0]["chunks"]] == [1, 2, 3]


def test_package_diverse_takes_one_per_post(db):
    p1 = add_post("p1", [("a", "post", None)])
    p2 = add_post("p2", [("b", "post", None)])
    p3 = add_post("p3", [("c", "post", None)])

    packaged = packaging.package_posts(
        [result(p1, 0.68, 0), result(p2, 0.67, 0), result(p3, 0.66, 0)],
        margin=0.05,
        budget=2500,
        max_chunks=3,
        radius=1,
    )

    assert [len(p["chunks"]) for p in packaged] == [1, 1, 1]


def test_package_multi_chunk_top_post_wins_small_margin(monkeypatch, db):
    monkeypatch.setattr(config, "RAG_PACKAGING", "adaptive")
    p1 = add_post("p1", [("a", "post", None), ("b", "post", None), ("c", "post", None)])
    p2 = add_post("p2", [("d", "post", None)])

    packaged = packaging.package_posts(
        [result(p1, 0.68, 1), result(p2, 0.67, 0)],
        margin=0.05,
        budget=2500,
        max_chunks=3,
        radius=1,
    )

    assert [len(p["chunks"]) for p in packaged] == [3]


def test_package_single_mode(monkeypatch, db):
    p1 = add_post("p1", [(str(i), "post", None) for i in range(5)])
    p2 = add_post("p2", [("x", "post", None)])
    monkeypatch.setattr(config, "RAG_PACKAGING", "single")

    packaged = packaging.package_posts(
        [result(p1, 0.72, 2), result(p2, 0.61, 0)],
        margin=0.05,
        budget=2500,
        max_chunks=3,
        radius=1,
    )

    assert [len(p["chunks"]) for p in packaged] == [1, 1]


def test_package_respects_budget(monkeypatch, db):
    monkeypatch.setattr(config, "RAG_PACKAGING", "adaptive")
    p1 = add_post("p1", [("x" * 900, "post", None) for _ in range(5)])

    packaged = packaging.package_posts(
        [result(p1, 0.72, 2)],
        margin=0.05,
        budget=1000,
        max_chunks=3,
        radius=1,
    )

    assert sum(len(c["text"]) for c in packaged[0]["chunks"]) <= 1000


def test_build_prompt_groups_chunks():
    results = [
        {
            "title": "문맥 교환",
            "source_type": "post",
            "text": "대표",
            "chunks": [{"text": "첫 청크"}, {"text": "둘째 청크"}],
        }
    ]

    prompt = build_prompt("질문", results)

    assert "[참고 1] 문맥 교환 (본문)" in prompt
    assert "첫 청크" in prompt
    assert "둘째 청크" in prompt
    assert "[질문] 질문" in prompt
