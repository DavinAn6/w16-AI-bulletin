"""Day 4 MCP Tool 테스트.

Client(server)로 같은 프로세스 안에서 연결한다. subprocess는 없지만 tools/list, tools/call
메시지와 SDK의 입력 검증, 오류 변환, 결과 직렬화는 실제로 거친다.
Gemini 호출(client.models)만 가짜로 바꾸고, DB는 테스트마다 임시 SQLite 파일을 쓴다.
실제 stdio 경로는 scripts/check_mcp.py로 확인한다.
"""

import asyncio
import logging
from types import SimpleNamespace

import numpy as np
import pytest
from mcp import Client

from app import db, llm, mcp_server, rag

# 가짜 질문 Vector. 첫 성분만 1이라서 Chunk Vector의 첫 성분이 곧 Score가 된다.
QUERY = [1.0] + [0.0] * (llm.EMBED_DIM - 1)


def vector(score: float) -> np.ndarray:
    """QUERY와의 cosine similarity가 score인 단위 Vector."""
    v = np.zeros(llm.EMBED_DIM, dtype=np.float32)
    v[0] = score
    v[1] = np.sqrt(1 - score**2)
    return v


class FakeModels:
    def __init__(self, fail_embed=False):
        self.fail_embed = fail_embed
        self.embed_inputs = []  # embed_content에 들어온 텍스트

    def embed_content(self, *, model, contents, config):
        self.embed_inputs += contents
        if self.fail_embed:
            raise RuntimeError("503 UNAVAILABLE")  # SDK 재시도 후 최종 실패
        return SimpleNamespace(
            embeddings=[SimpleNamespace(values=QUERY) for _ in contents]
        )


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    conn = db.connect()
    db.init_schema(conn)
    conn.close()


@pytest.fixture
def fake_models(monkeypatch):
    monkeypatch.setenv("GEMINI_EMBED_MODEL", "test-embed-model")

    def use(**kwargs):
        models = FakeModels(**kwargs)
        monkeypatch.setattr(llm, "get_client", lambda: SimpleNamespace(models=models))
        return models

    return use


def make_posts(spec, embed_model="test-embed-model") -> dict[str, int]:
    """[(제목, [Chunk별 Score], [Tag])]대로 Post와 RAG Index를 만들고 {제목: post_id}를 돌려준다."""
    conn = db.connect()
    ids, rows = {}, []
    for title, scores, tags in spec:
        post_id = db.create_post(conn, title, "본문", "student01", tags)
        ids[title] = post_id
        rows += [
            (post_id, i, f"제목: {title}", vector(s).tobytes(), embed_model, 768)
            for i, s in enumerate(scores)
        ]
    db.replace_chunks(conn, rows)
    conn.close()
    return ids


def call(name: str, arguments: dict):
    async def run():
        async with Client(mcp_server.server) as client:
            return await client.call_tool(name, arguments)

    return asyncio.run(run())


def list_tools():
    async def run():
        async with Client(mcp_server.server) as client:
            return (await client.list_tools()).tools

    return {tool.name: tool for tool in asyncio.run(run())}


def error_text(result) -> str:
    assert result.is_error
    return result.content[0].text


# Tool 목록


def test_list_tools_exposes_three_tools_with_schemas():
    tools = list_tools()

    assert set(tools) == {"get_post", "detect_duplicate", "suggest_tags"}
    assert tools["get_post"].input_schema["properties"]["post_id"]["minimum"] == 1
    draft = tools["detect_duplicate"].input_schema
    assert draft["required"] == ["body"]
    assert draft["properties"]["body"]["minLength"] == 1
    assert draft["properties"]["body"]["maxLength"] == 5000
    assert draft["properties"]["title"]["maxLength"] == 100
    assert set(tools["detect_duplicate"].output_schema["properties"]) == {
        "candidates",
        "search_truncated",
    }
    assert set(tools["suggest_tags"].output_schema["properties"]) == {
        "tags",
        "search_truncated",
    }


# get_post


def test_get_post_returns_post_with_tags_and_comments(fake_models):
    models = fake_models()
    conn = db.connect()
    post_id = db.create_post(conn, "문맥 교환", "본문", "student01", ["os", "thread"])
    db.create_comment(conn, post_id, "a", "두 번째", "2026-12-11T10:00:00")
    db.create_comment(conn, post_id, "b", "첫 번째", "2026-12-11T09:00:00")
    conn.close()

    result = call("get_post", {"post_id": post_id})

    assert not result.is_error
    post = result.structured_content
    assert post["title"] == "문맥 교환"
    assert post["tags"] == ["os", "thread"]
    assert [c["body"] for c in post["comments"]] == ["첫 번째", "두 번째"]
    assert models.embed_inputs == []  # Gemini를 부르지 않는다


def test_get_post_missing_id_is_tool_error():
    assert "#999 게시글을 찾을 수 없습니다." in error_text(
        call("get_post", {"post_id": 999})
    )


def test_get_post_rejects_non_positive_id():
    assert "greater than or equal to 1" in error_text(call("get_post", {"post_id": 0}))


# Draft 입력과 검색용 텍스트


@pytest.mark.parametrize(
    "arguments",
    [
        {"body": ""},
        {"body": "   "},
        {"body": "가" * 5001},
        {"body": "본문", "title": "가" * 101},
        {"title": "제목만"},
    ],
)
@pytest.mark.parametrize("tool", ["detect_duplicate", "suggest_tags"])
def test_draft_validation_rejects_before_search(fake_models, tool, arguments):
    models = fake_models()

    error_text(call(tool, arguments))

    assert models.embed_inputs == []  # 검증 실패면 Embedding까지 가지 않는다


def test_search_text_omits_empty_title():
    assert mcp_server.search_text("", "본문") == ("본문:\n본문", False)
    assert mcp_server.search_text("제목", "본문") == ("제목: 제목\n본문:\n본문", False)


def test_long_draft_is_cut_and_flagged(fake_models):
    models = fake_models()
    make_posts([("문맥 교환", [0.9], [])])

    short = call("detect_duplicate", {"body": "짧은 본문"}).structured_content
    long = call("detect_duplicate", {"body": "가" * 2500}).structured_content

    assert short["search_truncated"] is False
    assert long["search_truncated"] is True
    assert len(models.embed_inputs[-1]) == mcp_server.SEARCH_TEXT_MAX_CHARS


# detect_duplicate


def test_detect_duplicate_groups_chunks_by_post_max_score(fake_models):
    fake_models()
    # 긴 회고는 Chunk 2개. 두 번째 Chunk가 더 가깝다.
    ids = make_posts([("긴 회고", [0.70, 0.91234], []), ("문맥 교환", [0.8], [])])

    result = call("detect_duplicate", {"body": "질문", "title": "제목"})

    # 긴 회고는 한 번만, 최고 Score(반올림)로 나온다.
    assert result.structured_content["candidates"] == [
        {"id": ids["긴 회고"], "title": "긴 회고", "score": 0.912},
        {"id": ids["문맥 교환"], "title": "문맥 교환", "score": 0.8},
    ]


def test_detect_duplicate_threshold_uses_unrounded_score(fake_models):
    fake_models()
    ids = make_posts([("경계", [0.60], []), ("반올림하면 0.6", [0.5996], [])])

    candidates = call("detect_duplicate", {"body": "질문"}).structured_content[
        "candidates"
    ]

    # 0.5996은 반올림하면 0.6이지만 원래 Score로 비교하므로 빠진다.
    assert [c["id"] for c in candidates] == [ids["경계"]]


def test_detect_duplicate_returns_at_most_five(fake_models):
    fake_models()
    make_posts([(f"글 {i}", [0.9 - i * 0.01], []) for i in range(7)])

    candidates = call("detect_duplicate", {"body": "질문"}).structured_content[
        "candidates"
    ]

    assert [c["title"] for c in candidates] == [f"글 {i}" for i in range(5)]


def test_detect_duplicate_no_similar_post_is_empty_not_error(fake_models):
    fake_models()
    make_posts([("무관", [0.55], [])])

    result = call("detect_duplicate", {"body": "김치찌개 비법"})

    assert not result.is_error
    assert result.structured_content == {"candidates": [], "search_truncated": False}


# suggest_tags


def test_suggest_tags_sums_scores_of_top_three_posts(fake_models):
    fake_models()
    ids = make_posts(
        [
            ("P1", [0.9], ["a", "b"]),
            ("P2", [0.8], ["b", "c"]),
            ("P3", [0.7], ["c", "d"]),
            ("P4", [0.65], ["e"]),  # 4위라 Tag 집계에서 빠진다
        ]
    )

    tags = call("suggest_tags", {"body": "질문"}).structured_content["tags"]

    # b 1.7, c 1.5, a 0.9, d 0.7
    assert tags == [
        {"name": "b", "post_ids": [ids["P1"], ids["P2"]]},
        {"name": "c", "post_ids": [ids["P2"], ids["P3"]]},
        {"name": "a", "post_ids": [ids["P1"]]},
        {"name": "d", "post_ids": [ids["P3"]]},
    ]


def test_suggest_tags_ties_keep_first_seen_order_and_limit_five(fake_models):
    fake_models()
    make_posts([("P1", [0.9], ["t1", "t2", "t3", "t4"]), ("P2", [0.8], ["t5", "t6"])])

    tags = call("suggest_tags", {"body": "질문"}).structured_content["tags"]

    # P1의 Tag 4개는 모두 0.9로 동점 → 저장된 순서. 6개 중 5개만.
    assert [t["name"] for t in tags] == ["t1", "t2", "t3", "t4", "t5"]


def test_suggest_tags_counts_each_post_once(fake_models):
    fake_models()
    # A는 Chunk가 2개라 rag.search 결과에 두 번 나오지만 Tag에는 한 번만 기여한다.
    ids = make_posts(
        [("A", [0.7, 0.69], ["a"]), ("B", [0.8], ["b"]), ("C", [0.75], ["a"])]
    )

    tags = call("suggest_tags", {"body": "질문"}).structured_content["tags"]

    assert tags == [
        {"name": "a", "post_ids": [ids["C"], ids["A"]]},  # 0.75 + 0.7
        {"name": "b", "post_ids": [ids["B"]]},
    ]


def test_suggest_tags_handles_post_without_tags_and_no_match(fake_models):
    fake_models()
    make_posts([("Tag 없음", [0.9], []), ("무관", [0.5], ["x"])])

    result = call("suggest_tags", {"body": "질문"})

    assert not result.is_error
    assert result.structured_content == {"tags": [], "search_truncated": False}


# 오류


def test_empty_index_is_tool_error_with_rebuild_hint(fake_models):
    fake_models()

    for tool in ["detect_duplicate", "suggest_tags"]:
        assert "python -m scripts.build_index" in error_text(
            call(tool, {"body": "질문"})
        )


def test_index_model_mismatch_is_tool_error(fake_models):
    fake_models()
    make_posts([("다른 모델", [0.9], [])], embed_model="old-model")

    assert "모델·차원" in error_text(call("detect_duplicate", {"body": "질문"}))


def test_embedding_failure_is_tool_error_and_logged(fake_models, caplog):
    fake_models(fail_embed=True)
    make_posts([("문맥 교환", [0.9], [])])

    with caplog.at_level(logging.ERROR, logger="app.mcp_server"):
        text = error_text(call("suggest_tags", {"body": "질문"}))

    assert "AI 서비스 호출에 실패했습니다." in text
    assert "503 UNAVAILABLE" not in text  # 원인은 Client가 아니라 로그로
    assert "Gemini Embedding 호출 실패" in caplog.text


# rag.search(k=None)


def test_rag_search_k_none_returns_all_chunks_sorted(fake_models):
    fake_models()
    make_posts([("A", [0.5, 0.9], []), ("B", [0.7], []), ("C", [0.6], [])])

    conn = db.connect()
    all_chunks = rag.search(conn, "질문", k=None)
    top3 = rag.search(conn, "질문")
    conn.close()

    scores = [round(c["score"], 3) for c in all_chunks]
    assert scores == [0.9, 0.7, 0.6, 0.5]
    assert len(top3) == rag.TOP_K
