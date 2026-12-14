"""Day 3 RAG 질의응답 테스트.

Gemini API 호출(client.models)만 가짜로 바꾼다. 검색, Threshold, Context 구성, 응답 검증,
HTTP 변환과 SQLite 조회는 실제 코드가 실행된다.
"""

import json
from types import SimpleNamespace

import numpy as np
import pytest

from app import db, llm, rag

# 가짜 질문 Vector. 첫 성분만 1인 단위 Vector라서, Chunk Vector의 첫 성분이 곧 Score가 된다.
QUERY = [1.0] + [0.0] * (llm.EMBED_DIM - 1)


def vector(score: float) -> np.ndarray:
    """QUERY와의 cosine similarity가 score인 단위 Vector. 방향이 서로 달라야 순위를 검증할 수 있다."""
    v = np.zeros(llm.EMBED_DIM, dtype=np.float32)
    v[0] = score
    v[1] = np.sqrt(1 - score**2)
    return v


class FakeModels:
    """embed_content와 generate_content만 대신한다."""

    def __init__(self, reply=None, fail_embed=False, fail_generate=False):
        self.reply = reply  # generate_content가 돌려줄 response.text
        self.fail_embed = fail_embed
        self.fail_generate = fail_generate
        self.embed_calls = []
        self.generate_calls = []

    def embed_content(self, *, model, contents, config):
        self.embed_calls.append(config.task_type)
        if self.fail_embed:
            # SDK 재시도까지 다 쓰고 최종 실패한 상황
            raise RuntimeError("503 UNAVAILABLE")
        return SimpleNamespace(
            embeddings=[SimpleNamespace(values=QUERY) for _ in contents]
        )

    def generate_content(self, *, model, contents, config):
        self.generate_calls.append({"prompt": contents, "config": config})
        if self.fail_generate:
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        return SimpleNamespace(text=self.reply)


@pytest.fixture
def fake_models(client, monkeypatch):
    monkeypatch.setenv("GEMINI_EMBED_MODEL", "test-embed-model")
    monkeypatch.setenv("GEMINI_CHAT_MODEL", "test-chat-model")

    def use(**kwargs):
        models = FakeModels(**kwargs)
        monkeypatch.setattr(llm, "get_client", lambda: SimpleNamespace(models=models))
        return models

    return use


def make_index(spec: dict[str, list[float]], embed_model="test-embed-model") -> dict:
    """{제목: [Chunk별 Score]}대로 Post와 RAG Index를 만들고 {제목: post_id}를 돌려준다."""
    conn = db.connect()
    ids, rows = {}, []
    for title, scores in spec.items():
        post_id = db.create_post(conn, title, "본문", "student01", [])
        ids[title] = post_id
        rows += [
            (
                post_id,
                i,
                f"제목: {title}\n{title} 내용 {i}",
                vector(s).tobytes(),
                embed_model,
                768,
            )
            for i, s in enumerate(scores)
        ]
    db.replace_chunks(conn, rows)
    conn.close()
    return ids


# 상위 3개: 문맥 교환 0.9, 스레드 0.7·0.66 (같은 Post의 Chunk 2개). 웹 프록시 0.65는 4위.
DEFAULT_SPEC = {"문맥 교환": [0.9], "스레드": [0.7, 0.66], "웹 프록시": [0.65]}


def reply(source_ids, insufficient=False, answer="게시글 근거로 만든 답변"):
    return json.dumps(
        {
            "answer": answer,
            "source_ids": source_ids,
            "insufficient_evidence": insufficient,
        }
    )


def ask(client, question="문맥 교환 비용이 왜 스레드가 더 싼가요?"):
    return client.post("/api/rag/ask", json={"question": question})


# Retrieval


def test_search_returns_top_k_chunks_by_score(fake_models):
    models = fake_models()
    ids = make_index(DEFAULT_SPEC)

    conn = db.connect()
    results = rag.search(conn, "질문")
    conn.close()

    assert [(r["post_id"], r["chunk_index"]) for r in results] == [
        (ids["문맥 교환"], 0),
        (ids["스레드"], 0),
        (ids["스레드"], 1),
    ]
    assert [r["score"] for r in results] == pytest.approx([0.9, 0.7, 0.66], abs=1e-6)
    assert results[0]["title"] == "문맥 교환"
    assert models.embed_calls == ["RETRIEVAL_QUERY"]


def test_empty_index_is_503_without_api_call(client, fake_models):
    models = fake_models()

    response = ask(client)

    assert response.status_code == 503
    assert "build_index" in response.json()["detail"]
    assert models.embed_calls == []


def test_index_from_other_model_is_503(client, fake_models):
    fake_models()
    make_index(DEFAULT_SPEC, embed_model="other-model")

    response = ask(client)

    assert response.status_code == 503


# Threshold와 Context


def test_no_chunk_above_threshold_returns_insufficient_without_generation(
    client, fake_models
):
    models = fake_models()
    make_index({"딸기": [0.55], "김치찌개": [0.5]})

    response = ask(client)

    assert response.status_code == 200
    assert response.json() == {
        "answer": rag.NO_EVIDENCE_ANSWER,
        "insufficient_evidence": True,
        "sources": [],
    }
    assert models.generate_calls == []


def test_only_chunks_above_threshold_go_into_context(client, fake_models):
    ids = make_index({"문맥 교환": [0.9], "딸기": [0.55]})
    models = fake_models(reply=reply([ids["문맥 교환"]]))

    ask(client, question="문맥 교환 질문")

    prompt = models.generate_calls[0]["prompt"]
    assert "문맥 교환 질문" in prompt
    assert f"[Post {ids['문맥 교환']}]" in prompt
    assert "딸기" not in prompt


def test_generation_uses_schema_and_system_instruction(client, fake_models):
    ids = make_index(DEFAULT_SPEC)
    models = fake_models(reply=reply([ids["문맥 교환"]]))

    ask(client)

    config = models.generate_calls[0]["config"]
    assert config.response_mime_type == "application/json"
    assert config.response_schema is rag.RagAnswer
    assert config.system_instruction == rag.SYSTEM_INSTRUCTION
    # 4위(웹 프록시)는 Top-3 밖이라 Context에 들어가지 않는다.
    assert "웹 프록시" not in models.generate_calls[0]["prompt"]


# 응답 조합


def test_sufficient_answer_returns_sources_with_db_titles(client, fake_models):
    ids = make_index(DEFAULT_SPEC)
    fake_models(reply=reply([ids["스레드"], ids["문맥 교환"]]))

    response = ask(client)

    assert response.status_code == 200
    assert response.json() == {
        "answer": "게시글 근거로 만든 답변",
        "insufficient_evidence": False,
        "sources": [
            {"id": ids["스레드"], "title": "스레드"},
            {"id": ids["문맥 교환"], "title": "문맥 교환"},
        ],
    }


def test_partial_evidence_keeps_sources(client, fake_models):
    ids = make_index(DEFAULT_SPEC)
    fake_models(reply=reply([ids["문맥 교환"]], insufficient=True))

    body = ask(client).json()

    assert body["insufficient_evidence"] is True
    assert body["sources"] == [{"id": ids["문맥 교환"], "title": "문맥 교환"}]


def test_llm_insufficient_evidence_keeps_llm_answer(client, fake_models):
    make_index(DEFAULT_SPEC)
    fake_models(reply=reply([], insufficient=True, answer="수치를 다룬 글이 없어요."))

    response = ask(client)

    assert response.status_code == 200
    assert response.json() == {
        "answer": "수치를 다룬 글이 없어요.",
        "insufficient_evidence": True,
        "sources": [],
    }


# Citation 검증


def test_ids_outside_context_are_dropped_and_duplicates_removed(
    client, fake_models, caplog
):
    ids = make_index(DEFAULT_SPEC)
    # 웹 프록시는 DB에는 있지만 Context(Top-3)에는 없다. 999는 아예 없는 Post다.
    fake_models(
        reply=reply([ids["문맥 교환"], 999, ids["웹 프록시"], ids["문맥 교환"]])
    )

    response = ask(client)

    assert response.status_code == 200
    assert response.json()["sources"] == [
        {"id": ids["문맥 교환"], "title": "문맥 교환"}
    ]
    assert "Context 밖 source_ids 제거" in caplog.text


def test_all_ids_outside_context_is_output_error(client, fake_models):
    make_index(DEFAULT_SPEC)
    fake_models(reply=reply([999], insufficient=True))

    response = ask(client)

    assert response.status_code == 502
    assert response.json()["detail"] == "AI 응답을 처리하지 못했습니다."


def test_no_source_but_sufficient_is_output_error(client, fake_models):
    make_index(DEFAULT_SPEC)
    fake_models(reply=reply([], insufficient=False))

    response = ask(client)

    assert response.status_code == 502
    assert response.json()["detail"] == "AI 응답을 처리하지 못했습니다."


# 출력 형식 오류


@pytest.mark.parametrize(
    "text",
    [
        None,  # 응답 없음
        "",
        "JSON이 아닌 답변",
        '{"answer": "답변"}',  # 필드 누락
        '{"answer": "답변", "source_ids": "34", "insufficient_evidence": false}',  # 타입 오류
        '{"answer": "  ", "source_ids": [], "insufficient_evidence": true}',  # 빈 answer
    ],
)
def test_invalid_output_is_502(client, fake_models, caplog, text):
    make_index(DEFAULT_SPEC)
    fake_models(reply=text)

    response = ask(client)

    assert response.status_code == 502
    assert response.json()["detail"] == "AI 응답을 처리하지 못했습니다."
    assert "LLM 출력 오류" in caplog.text


# 외부 호출 실패


@pytest.mark.parametrize("failure", ["fail_embed", "fail_generate"])
def test_gemini_failure_is_502_with_call_message(client, fake_models, failure):
    make_index(DEFAULT_SPEC)
    fake_models(reply=reply([1]), **{failure: True})

    response = ask(client)

    assert response.status_code == 502
    assert response.json()["detail"] == "AI 서비스 호출에 실패했습니다."


# 입력 검증


@pytest.mark.parametrize("question", ["", "   ", "가" * 501])
def test_invalid_question_is_422(client, fake_models, question):
    models = fake_models()

    response = ask(client, question=question)

    assert response.status_code == 422
    assert models.embed_calls == []
