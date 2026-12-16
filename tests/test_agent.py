"""Day 5 Agent 테스트.

Gemini(client.models)만 가짜로 바꾼다. 가짜 모델은 정해 둔 응답을 순서대로 돌려준다.
- 문자열·dict: 분류, 요약, 최종 생성처럼 텍스트(JSON)로 답하는 호출
- 리스트: 판단 라운드의 Function Call 목록. 빈 리스트는 Tool 없이 끝내는 응답
Loop 정책(거부, 상한, 보완 호출)은 실제 모델로 재현하기 어려워서 이 방식으로 검증한다.

MCP는 in-process Client(server)로 연결한다. 자식 프로세스에는 임시 DB와 가짜 Gemini가
전달되지 않기 때문이다. 실제 stdio 경로는 scripts/check_agent.py로 확인한다.
"""

import json
from types import SimpleNamespace

import numpy as np
import pytest
from google.genai import types
from mcp import Client

from app import agent, db, llm, mcp_server

QUERY = [1.0] + [0.0] * (llm.EMBED_DIM - 1)

DRAFT = {"title": "", "body": "문맥 교환 비용이 왜 스레드가 더 싼가요?"}


def vector(score: float) -> np.ndarray:
    """QUERY와의 cosine similarity가 score인 단위 Vector."""
    v = np.zeros(llm.EMBED_DIM, dtype=np.float32)
    v[0] = score
    v[1] = np.sqrt(1 - score**2)
    return v


class FakeModels:
    def __init__(self, replies, fail_embed=False):
        self.replies = list(replies)
        self.fail_embed = fail_embed
        self.requests = []  # generate_content에 들어온 요청

    def embed_content(self, *, model, contents, config):
        if self.fail_embed:
            raise RuntimeError("503 UNAVAILABLE")
        return SimpleNamespace(
            embeddings=[SimpleNamespace(values=QUERY) for _ in contents]
        )

    def generate_content(self, *, model, contents, config):
        # Loop가 contents 리스트를 계속 늘리므로 요청 시점의 내용을 복사해 둔다.
        snapshot = list(contents) if isinstance(contents, list) else contents
        self.requests.append(SimpleNamespace(contents=snapshot, config=config))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, list):
            parts = [
                types.Part(function_call=types.FunctionCall(name=name, args=args))
                for name, args in reply
            ] or [types.Part(text="완료")]
            calls = [part.function_call for part in parts if part.function_call]
            return SimpleNamespace(
                text=None if calls else "완료",
                function_calls=calls or None,
                candidates=[
                    SimpleNamespace(content=types.Content(role="model", parts=parts))
                ],
            )
        text = reply if isinstance(reply, str) else json.dumps(reply)
        return SimpleNamespace(text=text, function_calls=None, candidates=[])

    def rounds(self):
        """Tool을 선언한 요청(판단 라운드)만 돌려준다."""
        return [r for r in self.requests if r.config.tools]


@pytest.fixture
def env(client, tmp_path, monkeypatch):
    """임시 DB(client fixture), 임시 로그 파일, in-process MCP를 쓰도록 바꾼다."""
    monkeypatch.setenv("GEMINI_EMBED_MODEL", "test-embed-model")
    monkeypatch.setenv("GEMINI_CHAT_MODEL", "test-chat-model")
    monkeypatch.setattr(agent, "LOG_PATH", tmp_path / "agent.log")
    monkeypatch.setattr(agent, "open_mcp", lambda: Client(mcp_server.server))

    def use(replies=(), **kwargs):
        models = FakeModels(replies, **kwargs)
        monkeypatch.setattr(llm, "get_client", lambda: SimpleNamespace(models=models))
        return models

    return SimpleNamespace(client=client, use=use, log=tmp_path / "agent.log")


def make_posts(spec) -> list[int]:
    """[(제목, Score, [Tag])]대로 Post와 RAG Index를 만들고 Post ID 목록을 돌려준다."""
    conn = db.connect()
    ids, rows = [], []
    for title, score, tags in spec:
        post_id = db.create_post(conn, title, f"{title} 본문", "student01", tags)
        ids.append(post_id)
        rows.append(
            (
                post_id,
                0,
                f"제목: {title}",
                vector(score).tobytes(),
                "test-embed-model",
                768,
            )
        )
    db.replace_chunks(conn, rows)
    conn.close()
    return ids


def run_agent(client, **body):
    response = client.post("/api/agent/run", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def check(draft=DRAFT):
    return {"type": "duplicate_check", "draft": draft}


def judgment(comparisons, recommendation="new_post", target=None, **extra):
    return {
        "comparisons": [
            {"post_id": post_id, "same_core_question": answer, "evidence": "근거"}
            for post_id, answer in comparisons
        ],
        "recommendation": recommendation,
        "target_post_id": target,
        "recommendation_reason": "이유",
        "suggested_title": extra.get("title", "스레드 문맥 교환이 더 싼 이유"),
        "suggested_tags": extra.get("tags", ["thread"]),
    }


def trace(result):
    return [(t["name"], t["by"], t["outcome"]) for t in result["tools"]]


def function_responses(request):
    """판단 라운드 요청의 마지막 Content(직전 호출들의 Function Response)."""
    return [part.function_response for part in request.contents[-1].parts]


# 요청 검증


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"type": "duplicate_check"},
        {"type": "duplicate_check", "draft": DRAFT, "message": "질문"},
        {"type": "summarize", "draft": DRAFT},
        {"type": "summarize", "post_id": 0},
        {"type": "question", "message": "질문"},
        {"message": "질문", "post_id": 3},
        {"message": "   "},
        {"message": "가" * 501},
        {"type": "writing_help", "draft": {"title": "", "body": " "}},
    ],
)
def test_invalid_field_combinations_return_422(env, body):
    assert env.client.post("/api/agent/run", json=body).status_code == 422


# 요청 유형 결정


def test_button_request_skips_classification(env):
    make_posts([("문맥 교환", 0.8, [])])
    models = env.use([[], judgment([(1, "yes")])])  # 바로 끝냄 → 보완 호출 → 최종 생성

    result = run_agent(env.client, **check())

    assert result["type_source"] == "ui"
    # 첫 호출부터 판단 라운드다. 분류 Schema 요청이 없다.
    assert models.requests[0].config.tools
    assert all(
        r.config.response_schema is not agent.Classification for r in models.requests
    )


def test_free_text_question_uses_rag_answer_without_mcp(env, monkeypatch):
    make_posts([("문맥 교환", 0.8, [])])
    env.use(
        [
            {"type": "question", "has_draft": False},
            {"answer": "답", "source_ids": [1], "insufficient_evidence": False},
        ]
    )

    def no_mcp():
        raise AssertionError("question은 MCP를 열지 않는다")

    monkeypatch.setattr(agent, "open_mcp", no_mcp)

    result = run_agent(env.client, message="문맥 교환 비용이 왜 싸요?")

    assert result["type"] == "question"
    assert result["type_source"] == "llm"
    assert result["status"] == "ok"
    # rag.answer() 결과를 그대로 담는다.
    assert result["result"] == {
        "answer": "답",
        "insufficient_evidence": False,
        "sources": [{"id": 1, "title": "문맥 교환"}],
    }
    assert trace(result) == [("rag.answer", "agent_code", "ok")]
    assert result["tools"][0]["kind"] == "rag"


def test_question_without_index_fails_with_reason(env):
    env.use([{"type": "question", "has_draft": False}])

    result = run_agent(env.client, message="질문")

    assert result["status"] == "failed"
    assert "build_index" in result["message"]
    assert result["tools"][0]["outcome"] == "error"


def test_unsupported_request_calls_no_tool(env):
    env.use([{"type": "unsupported", "has_draft": False}])

    result = run_agent(env.client, message="이번 주 리포트 만들어 줘")

    assert result["status"] == "unsupported"
    assert result["type"] is None
    assert result["result"] is None
    assert result["tools"] == []


def test_draft_request_without_draft_needs_input(env):
    env.use([{"type": "duplicate_check", "has_draft": False}])

    result = run_agent(env.client, message="이 질문 올려도 될까요?")

    assert result["status"] == "needs_input"
    assert result["tools"] == []


def test_summarize_without_post_id_needs_input(env):
    env.use([{"type": "summarize", "has_draft": False}])

    result = run_agent(env.client, message="이 글 댓글 요약해 줘")

    assert result["status"] == "needs_input"
    assert result["tools"] == []


@pytest.mark.parametrize(
    "text, expected",
    [
        ("#34 댓글 정리해 줘", {34}),
        ("34번 글 요약", {34}),
        ("34번 게시글 요약", {34}),
        ("게시글 34 요약", {34}),
        ("글 34번 정리", {34}),
        ("3단계에서 34초 걸린 이유", set()),
        ("34번 댓글 요약", set()),
        ("댓글 34개 정리", set()),
        ("이 글 3단계 정리", set()),
        ("#3과 #4 비교", {3, 4}),
    ],
)
def test_find_post_ids_accepts_only_post_identifiers(text, expected):
    assert agent.find_post_ids(text) == expected


def test_classification_failure_is_failed_run(env):
    env.use([RuntimeError("429 RESOURCE_EXHAUSTED")])

    result = run_agent(env.client, message="질문")

    assert result["status"] == "failed"
    assert result["type"] is None
    assert result["message"] == agent.LLM_CALL_FAILED


# 단순 경로: summarize, writing_help


def test_summarize_post_without_comments_still_summarizes_body(env):
    (post_id,) = make_posts([("문맥 교환", 0.8, [])])
    models = env.use(["본문 요약. 댓글은 없어요."])

    result = run_agent(env.client, type="summarize", post_id=post_id)

    assert result["status"] == "ok"
    assert result["result"] == {
        "post": {"id": post_id, "title": "문맥 교환"},
        "summary": "본문 요약. 댓글은 없어요.",
        "comment_count": 0,
    }
    assert "댓글: 없음" in models.requests[0].contents
    assert trace(result) == [("get_post", "agent_code", "ok")]


def test_summarize_free_text_reads_post_id_from_message(env):
    (post_id,) = make_posts([("문맥 교환", 0.8, [])])
    conn = db.connect()
    db.create_comment(conn, post_id, "student02", "주소 공간을 공유해서요")
    conn.close()
    models = env.use([{"type": "summarize", "has_draft": False}, "요약"])

    result = run_agent(env.client, message=f"#{post_id} 댓글 흐름 정리해 줘")

    assert result["result"]["comment_count"] == 1
    assert result["tools"][0]["args"] == {"post_id": post_id}
    assert "주소 공간을 공유해서요" in models.requests[1].contents


def test_summarize_missing_post_fails_with_tool_message(env):
    env.use([])

    result = run_agent(env.client, type="summarize", post_id=999)

    assert result["status"] == "failed"
    assert "#999 게시글을 찾을 수 없습니다." in result["message"]
    assert result["tools"][0]["error"] == result["message"]


def test_writing_help_cleans_title_and_tags(env):
    make_posts([("문맥 교환", 0.8, ["thread", "os"])])
    env.use(
        [
            {
                "suggested_title": "  스레드 전환 비용  ",
                "suggested_tags": ["#Thread", "thread", "a" * 21, "os", "x", "y", "z"],
            }
        ]
    )

    result = run_agent(env.client, type="writing_help", draft=DRAFT)

    assert result["status"] == "ok"
    assert result["result"]["suggested_title"] == "스레드 전환 비용"
    # 정규화, 중복 제거, 20자 초과 제거, 최대 5개
    assert result["result"]["suggested_tags"] == ["thread", "os", "x", "y", "z"]
    assert result["result"]["existing_tags"] == [
        {"name": "thread", "post_ids": [1]},
        {"name": "os", "post_ids": [1]},
    ]
    assert trace(result) == [("suggest_tags", "agent_code", "ok")]


def test_writing_help_with_failed_tag_tool_is_partial(env):
    make_posts([("문맥 교환", 0.8, ["thread"])])
    env.use(
        [{"suggested_title": "제목", "suggested_tags": ["thread"]}], fail_embed=True
    )

    result = run_agent(env.client, type="writing_help", draft=DRAFT)

    assert result["status"] == "partial"
    assert result["result"]["existing_tags"] == []
    assert "suggest_tags" in result["message"]


def test_too_long_suggested_title_is_output_error(env):
    make_posts([("문맥 교환", 0.8, [])])
    env.use([{"suggested_title": "가" * 101, "suggested_tags": []}])

    result = run_agent(env.client, type="writing_help", draft=DRAFT)

    assert result["status"] == "failed"
    assert result["message"] == agent.LLM_OUTPUT_FAILED
    assert result["result"] is None
    assert len(result["tools"]) == 1  # Trace는 유지한다


# duplicate_check Loop


def test_duplicate_check_happy_path(env):
    a, b, _ = make_posts(
        [
            ("문맥 교환", 0.8, ["thread"]),
            ("스레드 기초", 0.7, ["thread", "os"]),
            ("요리", 0.3, []),
        ]
    )
    models = env.use(
        [
            [("detect_duplicate", {})],
            [("get_post", {"post_id": a}), ("get_post", {"post_id": b})],
            [],
            judgment([(a, "yes"), (b, "no")], "comment_on_existing", a),
        ]
    )

    result = run_agent(env.client, **check())

    assert result["status"] == "ok"
    assert trace(result) == [
        ("detect_duplicate", "model", "ok"),
        ("get_post", "model", "ok"),
        ("get_post", "model", "ok"),
        ("suggest_tags", "agent_code", "ok"),  # 모델이 빠뜨린 필수 호출
    ]
    body = result["result"]
    assert body["assessment"] == "likely"
    assert body["recommendation"] == "comment_on_existing"
    assert body["target_post_id"] == a
    assert [(p["id"], p["read_status"]) for p in body["related_posts"]] == [
        (a, "read"),
        (b, "read"),
    ]
    assert body["related_posts"][0]["title"] == "문맥 교환"  # Tool 결과의 제목
    assert body["existing_tags"][0]["name"] == "thread"
    assert body["search_truncated"] is False
    # Draft를 받는 Tool은 인자 없이 선언한다.
    declarations = models.rounds()[0].config.tools[0].function_declarations
    schemas = {d.name: d.parameters_json_schema for d in declarations}
    assert schemas["detect_duplicate"] is None
    assert schemas["get_post"]["properties"]["post_id"]["minimum"] == 1


def test_every_call_in_one_response_gets_a_function_response(env):
    a, b = make_posts([("문맥 교환", 0.8, []), ("스레드 기초", 0.7, [])])
    models = env.use(
        [
            [("detect_duplicate", {})],
            # 한 응답에 3개: 허용, 후보 밖 ID(거부), 허용
            [
                ("get_post", {"post_id": a}),
                ("get_post", {"post_id": 999}),
                ("get_post", {"post_id": b}),
            ],
            [],
            judgment([(a, "no"), (b, "no")]),
        ]
    )

    result = run_agent(env.client, **check())

    responses = function_responses(models.rounds()[2])
    assert [r.name for r in responses] == ["get_post", "get_post", "get_post"]
    assert responses[0].response["id"] == a
    assert responses[1].response == {"error": "rejected: 검색 후보에 없는 ID"}
    assert responses[2].response["id"] == b
    assert ("get_post", "model", "rejected") in trace(result)
    assert result["status"] == "ok"  # 거부는 실패가 아니다
    assert result["result"]["assessment"] == "not_found"


def test_get_post_before_search_is_rejected(env):
    (a,) = make_posts([("문맥 교환", 0.8, [])])
    env.use(
        [[("get_post", {"post_id": a})], [("detect_duplicate", {})], [], judgment([])]
    )

    result = run_agent(env.client, **check())

    assert result["tools"][0]["outcome"] == "rejected"
    assert "detect_duplicate 성공 전" in result["tools"][0]["error"]


def test_same_call_key_runs_once(env):
    (a,) = make_posts([("문맥 교환", 0.8, [])])
    env.use(
        [
            [("detect_duplicate", {})],
            [("get_post", {"post_id": a})],
            [("get_post", {"post_id": a}), ("detect_duplicate", {})],
            [],
            judgment([(a, "yes")]),
        ]
    )

    result = run_agent(env.client, **check())

    rejected = [t for t in result["tools"] if t["outcome"] == "rejected"]
    assert [t["name"] for t in rejected] == ["get_post", "detect_duplicate"]
    assert all("이미 호출함" in t["error"] for t in rejected)
    executed = [t for t in result["tools"] if t["outcome"] != "rejected"]
    assert [t["name"] for t in executed] == [
        "detect_duplicate",
        "get_post",
        "suggest_tags",
    ]


def test_round_limit_stops_loop_then_fills_required(env):
    (a,) = make_posts([("문맥 교환", 0.8, [])])
    # 모델이 같은 호출을 계속 요청한다. 6라운드에서 멈춰야 한다.
    models = env.use([[("detect_duplicate", {})]] * 6 + [judgment([(a, "yes")])])

    result = run_agent(env.client, **check())

    assert len(models.rounds()) == agent.MAX_ROUNDS
    assert result["status"] == "ok"
    assert trace(result)[-2:] == [
        ("get_post", "agent_code", "ok"),
        ("suggest_tags", "agent_code", "ok"),
    ]
    assert "stop_reason=round_limit" in env.log.read_text(encoding="utf-8")


def test_model_ending_without_tools_gets_all_required_calls(env):
    a, _ = make_posts([("문맥 교환", 0.8, []), ("스레드 기초", 0.7, [])])
    env.use([[], judgment([(a, "partly")])])

    result = run_agent(env.client, **check())

    # 후보는 Score 순이고, 성공 1건이면 더 읽지 않는다.
    assert trace(result) == [
        ("detect_duplicate", "agent_code", "ok"),
        ("get_post", "agent_code", "ok"),
        ("suggest_tags", "agent_code", "ok"),
    ]
    assert result["tools"][1]["args"] == {"post_id": a}
    assert result["result"]["assessment"] == "partial"
    statuses = [p["read_status"] for p in result["result"]["related_posts"]]
    assert statuses == ["read", "not_read"]


def test_no_candidates_is_not_found_and_still_suggests_tags(env):
    make_posts([("요리", 0.3, [])])
    env.use([[("detect_duplicate", {})], [], judgment([])])

    result = run_agent(env.client, **check())

    assert result["status"] == "ok"
    assert result["result"]["assessment"] == "not_found"
    assert result["result"]["related_posts"] == []
    assert [t["name"] for t in result["tools"]] == ["detect_duplicate", "suggest_tags"]


def test_search_failure_fails_without_tag_tool(env):
    make_posts([("문맥 교환", 0.8, [])])
    models = env.use([[("detect_duplicate", {})]], fail_embed=True)

    result = run_agent(env.client, **check())

    assert result["status"] == "failed"
    assert result["result"] is None
    assert "AI 서비스 호출에 실패했습니다." in result["message"]
    assert [t["name"] for t in result["tools"]] == ["detect_duplicate"]
    assert len(models.requests) == 1  # 최종 생성도 하지 않는다


def test_failed_read_tries_next_candidate(env, monkeypatch):
    a, b = make_posts([("문맥 교환", 0.8, []), ("스레드 기초", 0.7, [])])
    real_get_post = db.get_post
    monkeypatch.setattr(
        db, "get_post", lambda conn, pid: None if pid == a else real_get_post(conn, pid)
    )
    env.use(
        [
            [("detect_duplicate", {})],
            [("get_post", {"post_id": a})],
            [],
            judgment([(b, "no")]),
        ]
    )

    result = run_agent(env.client, **check())

    assert trace(result) == [
        ("detect_duplicate", "model", "ok"),
        ("get_post", "model", "error"),
        ("get_post", "agent_code", "ok"),  # 다른 후보를 보완 조회
        ("suggest_tags", "agent_code", "ok"),
    ]
    assert result["status"] == "partial"
    assert f"#{a} 게시글을 찾을 수 없습니다." in result["message"]
    statuses = {p["id"]: p["read_status"] for p in result["result"]["related_posts"]}
    assert statuses == {a: "failed", b: "read"}


def test_all_reads_failed_is_unknown_and_withheld(env, monkeypatch):
    make_posts([("문맥 교환", 0.8, []), ("스레드 기초", 0.7, [])])
    monkeypatch.setattr(db, "get_post", lambda conn, pid: None)
    models = env.use([[], judgment([], "new_post")])

    result = run_agent(env.client, **check())

    assert result["status"] == "partial"
    assert result["result"]["assessment"] == "unknown"
    assert (
        result["result"]["recommendation"] == "withheld"
    )  # 모델의 new_post를 덮어쓴다
    assert result["result"]["target_post_id"] is None
    assert [t["outcome"] for t in result["tools"] if t["name"] == "get_post"] == [
        "error",
        "error",
    ]
    assert "원문을 하나도 읽지 못했다" in models.requests[-1].contents


@pytest.mark.parametrize(
    "comparisons",
    [
        [],  # 읽은 글 누락
        [(1, "yes"), (1, "no")],  # 중복
        [(1, "yes"), (2, "no")],  # 읽지 않은 글
    ],
)
def test_comparisons_must_match_read_posts(env, comparisons):
    make_posts([("문맥 교환", 0.8, []), ("스레드 기초", 0.7, [])])
    env.use(
        [
            [("detect_duplicate", {})],
            [("get_post", {"post_id": 1})],
            [],
            judgment(comparisons),
        ]
    )

    result = run_agent(env.client, **check())

    assert result["status"] == "failed"
    assert result["message"] == agent.LLM_OUTPUT_FAILED
    assert result["result"] is None
    assert len(result["tools"]) == 3  # 실패해도 Trace는 남는다


@pytest.mark.parametrize("target, answer", [(2, "yes"), (1, "no"), (None, "yes")])
def test_comment_target_must_be_read_and_matching(env, target, answer):
    make_posts([("문맥 교환", 0.8, []), ("스레드 기초", 0.7, [])])
    env.use(
        [
            [("detect_duplicate", {})],
            [("get_post", {"post_id": 1})],
            [],
            judgment([(1, answer)], "comment_on_existing", target),
        ]
    )

    result = run_agent(env.client, **check())

    assert result["status"] == "failed"
    assert result["message"] == agent.LLM_OUTPUT_FAILED


def test_long_draft_reports_search_truncated(env):
    make_posts([("문맥 교환", 0.8, [])])
    env.use([[], judgment([(1, "no")])])

    result = run_agent(env.client, **check({"title": "", "body": "가" * 2500}))

    assert result["result"]["search_truncated"] is True


def test_round_call_failure_keeps_trace(env):
    make_posts([("문맥 교환", 0.8, [])])
    env.use([[("detect_duplicate", {})], RuntimeError("500 INTERNAL")])

    result = run_agent(env.client, **check())

    assert result["status"] == "failed"
    assert result["message"] == agent.LLM_CALL_FAILED
    assert trace(result) == [("detect_duplicate", "model", "ok")]


def test_mcp_connection_failure(env, monkeypatch):
    env.use([])

    def broken():
        raise OSError("spawn failed")

    monkeypatch.setattr(agent, "open_mcp", broken)

    result = run_agent(env.client, **check())

    assert result["status"] == "failed"
    assert result["message"] == agent.MCP_CONNECT_FAILED


def test_free_text_draft_uses_whole_message(env):
    make_posts([("문맥 교환", 0.8, [])])
    message = "문맥 교환 비용이 헷갈립니다. 이 질문을 올려도 될까요?"
    models = env.use(
        [{"type": "duplicate_check", "has_draft": True}, [], judgment([(1, "yes")])]
    )

    result = run_agent(env.client, message=message)

    assert result["type"] == "duplicate_check"
    assert result["type_source"] == "llm"
    first_round = models.rounds()[0].contents[0].parts[0].text
    assert message in first_round


# 저장 분리, 로그


def test_agent_run_does_not_save_posts(env):
    make_posts([("문맥 교환", 0.8, [])])
    env.use([[], judgment([(1, "yes")], "comment_on_existing", 1)])
    conn = db.connect()
    before = len(db.list_posts(conn))

    run_agent(env.client, **check())

    assert len(db.list_posts(conn)) == before
    conn.close()


def test_log_file_records_run_without_raw_text(env):
    make_posts([("문맥 교환", 0.8, [])])
    env.use([[("detect_duplicate", {})], [], judgment([(1, "no")])])

    result = run_agent(env.client, **check())

    log = env.log.read_text(encoding="utf-8")
    lines = [line for line in log.splitlines() if f"run={result['run_id']}" in line]
    assert "event=start type=duplicate_check source=ui" in lines[0]
    assert "event=end status=ok stop_reason=model_done" in lines[-1]
    assert any("tool=detect_duplicate by=model" in line for line in lines)
    assert any("tool=suggest_tags by=agent_code" in line for line in lines)
    assert DRAFT["body"] not in log


def test_log_file_has_no_traceback(env):
    make_posts([("문맥 교환", 0.8, [])])
    env.use([[], "not json"])

    result = run_agent(env.client, **check())

    assert result["status"] == "failed"
    log = env.log.read_text(encoding="utf-8")
    assert "event=llm_error error_type=LLMOutputError" in log
    assert "Traceback" not in log
    assert "not json" not in log  # 원본 응답은 콘솔에만
