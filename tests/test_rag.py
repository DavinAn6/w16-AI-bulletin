from types import SimpleNamespace

import numpy as np
import pytest

from app import db, llm, rag


@pytest.fixture
def conn(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setenv("GEMINI_EMBED_MODEL", "test-embed-model")
    conn = db.connect()
    db.init_schema(conn)
    yield conn
    conn.close()


class FakeModels:
    """Gemini API 호출 부분(client.models.embed_content)만 대신한다.

    응답 파싱, 검증, 정규화, 저장은 실제 코드가 그대로 실행된다.
    """

    def __init__(self, dim=llm.EMBED_DIM, fail=False):
        self.dim = dim
        self.fail = fail
        self.calls = []

    def embed_content(self, *, model, contents, config):
        self.calls.append({"count": len(contents), "task_type": config.task_type})
        if self.fail:
            # SDK 재시도까지 다 쓰고 최종 실패한 상황
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        # 길이가 1이 아닌 Vector를 돌려줘서 정규화가 실제로 일어나는지 본다.
        return SimpleNamespace(
            embeddings=[
                SimpleNamespace(values=[float(i + 2)] * self.dim)
                for i in range(len(contents))
            ]
        )


@pytest.fixture
def fake_models(monkeypatch):
    def use(**kwargs):
        models = FakeModels(**kwargs)
        monkeypatch.setattr(llm, "get_client", lambda: SimpleNamespace(models=models))
        return models

    return use


def add_post(
    conn, title="프로세스와 스레드", body="문맥 교환 비용이 궁금합니다.", tags=("os",)
):
    return db.create_post(conn, title, body, "student01", list(tags))


def chunk_rows(conn):
    return conn.execute(
        "SELECT post_id, chunk_index, text, embedding, embed_model, dim"
        " FROM chunks ORDER BY post_id, chunk_index"
    ).fetchall()


# RAG Document


def test_document_has_title_tags_body_and_comments_without_authors(conn):
    post_id = add_post(conn, tags=["os", "thread"])
    db.create_comment(conn, post_id, "졸린 수달", "스레드는 주소 공간을 공유해요.")

    document = rag.to_document(db.get_post(conn, post_id))

    assert document == (
        "제목: 프로세스와 스레드\n"
        "태그: os, thread\n"
        "본문:\n"
        "문맥 교환 비용이 궁금합니다.\n"
        "댓글:\n"
        "- 스레드는 주소 공간을 공유해요."
    )
    assert "student01" not in document
    assert "졸린 수달" not in document


def test_document_omits_empty_tags_and_comments(conn):
    post_id = add_post(conn, tags=[])

    document = rag.to_document(db.get_post(conn, post_id))

    assert document == "제목: 프로세스와 스레드\n본문:\n문맥 교환 비용이 궁금합니다."


# Chunk


def test_short_document_is_one_chunk():
    assert rag.split_chunks("가" * 500, "제목") == ["가" * 500]


def test_long_document_is_split_with_overlap_and_title_header():
    document = "".join(str(i % 10) for i in range(1036))

    chunks = rag.split_chunks(document, "긴 글")

    assert chunks == [
        document[0:500],
        "제목: 긴 글\n" + document[400:900],
        "제목: 긴 글\n" + document[800:1036],
    ]


def test_split_stops_when_chunk_reaches_end():
    # [400:900]이 끝에 닿으므로 overlap만 남은 [800:900] Chunk를 만들지 않는다.
    chunks = rag.split_chunks("가" * 900, "제목")

    assert len(chunks) == 2


# RAG Index


def test_build_index_saves_normalized_embeddings_linked_to_posts(conn, fake_models):
    models = fake_models()
    short_id = add_post(conn, title="짧은 글")
    long_id = add_post(conn, title="긴 글", body="가" * 700)  # Document 약 720자 → 2개

    count = rag.build_index(conn)

    rows = chunk_rows(conn)
    assert count == len(rows) == 3
    assert [(r["post_id"], r["chunk_index"]) for r in rows] == [
        (short_id, 0),
        (long_id, 0),
        (long_id, 1),
    ]
    for row in rows:
        vector = np.frombuffer(row["embedding"], dtype=np.float32)
        assert vector.shape == (768,)
        assert np.linalg.norm(vector) == pytest.approx(1.0, abs=1e-6)
        assert row["embed_model"] == "test-embed-model"
        assert row["dim"] == 768
    assert models.calls == [{"count": 3, "task_type": "RETRIEVAL_DOCUMENT"}]


def test_build_index_sends_at_most_20_chunks_per_request(conn, fake_models):
    models = fake_models()
    for i in range(25):
        add_post(conn, title=f"글 {i}")

    rag.build_index(conn)

    assert [call["count"] for call in models.calls] == [20, 5]


def test_rebuild_replaces_previous_index(conn, fake_models):
    fake_models()
    add_post(conn, title="첫 글")
    rag.build_index(conn)
    add_post(conn, title="두 번째 글")

    rag.build_index(conn)

    assert len(chunk_rows(conn)) == 2


def test_failed_rebuild_keeps_previous_index(conn, fake_models):
    fake_models()
    add_post(conn)
    rag.build_index(conn)
    before = chunk_rows(conn)

    add_post(conn, title="새 글")
    fake_models(fail=True)
    with pytest.raises(RuntimeError):
        rag.build_index(conn)

    assert chunk_rows(conn) == before


def test_embed_rejects_wrong_dimension(fake_models):
    fake_models(dim=767)

    with pytest.raises(ValueError):
        llm.embed(["텍스트"], "RETRIEVAL_DOCUMENT")


def test_embed_rejects_zero_vector(monkeypatch):
    zero = SimpleNamespace(embeddings=[SimpleNamespace(values=[0.0] * 768)])
    models = SimpleNamespace(embed_content=lambda **kwargs: zero)
    monkeypatch.setattr(llm, "get_client", lambda: SimpleNamespace(models=models))
    monkeypatch.setenv("GEMINI_EMBED_MODEL", "test-embed-model")

    with pytest.raises(ValueError):
        llm.embed(["텍스트"], "RETRIEVAL_DOCUMENT")
