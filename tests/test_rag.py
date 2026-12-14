"""RAG 검색·답변·API (Day 3)."""

import config
import llm
import repo
from rag import answer, retriever, summary


def add_post(title, chunks, body="본문"):
    post = repo.create_post(title=title, body=body, author="a", tags=["os"])
    repo.replace_chunks(
        post["id"],
        [
            {
                "text": text,
                "embedding": vec,
                "model": "test",
                "source_type": "post",
            }
            for text, vec in chunks
        ],
    )
    return post


def fake_embed(vec):
    return lambda texts: [vec for _ in texts]


def test_search_groups_by_post_and_orders_by_score(db):
    add_post("A", [("a1", [1.0, 0.0])])
    add_post("B", [("b1", [0.0, 1.0])])
    add_post("C", [("c1", [0.8, 0.6])])

    results = retriever.search("q", embed_fn=fake_embed([1.0, 0.0]), k=3)

    assert [r["title"] for r in results] == ["A", "C", "B"]


def test_search_returns_one_chunk_per_post(db):
    add_post("A", [("a1", [1.0, 0.0]), ("a2", [0.9, 0.1])])

    results = retriever.search("q", embed_fn=fake_embed([1.0, 0.0]), k=5)

    assert len(results) == 1
    assert results[0]["text"] == "a1"


def test_search_respects_k(db):
    for i in range(4):
        add_post(f"P{i}", [(f"t{i}", [1.0, i * 0.01])])

    results = retriever.search("q", embed_fn=fake_embed([1.0, 0.0]), k=2)

    assert len(results) == 2


def test_search_ranks_by_dense_only(db):
    add_post("dense", [("본문", [1.0, 0.0])])
    add_post("keyword", [("시간 동기화 NTP UTC", [0.9, 0.1])])

    results = retriever.search("시간 동기화", embed_fn=fake_embed([1.0, 0.0]), k=2)

    assert [r["title"] for r in results] == ["dense", "keyword"]


def test_search_empty(db):
    assert retriever.search("q", embed_fn=fake_embed([1.0, 0.0])) == []


def test_build_prompt_contains_refs_and_question():
    results = [
        {"post_id": "p1", "title": "문맥 교환", "text": "본문", "source_type": "post", "score": 0.9},
        {"post_id": "p2", "title": "스레드", "text": "댓글", "source_type": "comment", "score": 0.8},
    ]

    prompt = answer.build_prompt("왜 비싼가?", results)

    assert "[참고 1]" in prompt and "[참고 2]" in prompt
    assert "문맥 교환" in prompt and "왜 비싼가?" in prompt
    assert "댓글" in prompt


def test_named_post_comment_summary_uses_target_post(db):
    target = add_post(
        "프로젝트 회고: 협업 방식 개선 전략", [("타깃 본문", [1.0, 0.0])]
    )
    other = add_post(
        "리뷰 미팅에서 발생한 협업 방식 혼란", [("다른 글 본문", [1.0, 0.0])]
    )
    repo.add_comment(
        post_id=target["id"], author="student04", body="문서화가 부족했습니다."
    )
    repo.add_comment(
        post_id=other["id"], author="student08", body="리뷰 시간이 부족했습니다."
    )

    prompts = []

    def fake_chat(messages, **kw):
        prompts.append(messages[1]["content"])
        return "타깃 글 댓글 요약"

    result = answer.answer_question(
        "프로젝트 회고: 협업 방식 개선 전략 이라는 게시글 댓글 내용 정리해줘",
        embed_fn=fake_embed([1.0, 0.0]),
        chat_fn=fake_chat,
    )

    assert result["mode"] == "answer"
    assert result["answer"] == "타깃 글 댓글 요약"
    assert [s["title"] for s in result["sources"]] == [target["title"]]
    assert "문서화가 부족했습니다" in prompts[0]
    assert "리뷰 시간이 부족했습니다" not in prompts[0]


def test_named_post_comment_summary_without_comments(db):
    target = add_post("댓글 없는 글", [("본문", [1.0, 0.0])])

    result = answer.answer_question(
        "댓글 없는 글 이라는 게시글 댓글 정리해줘",
        embed_fn=fake_embed([1.0, 0.0]),
        chat_fn=lambda *a, **kw: "호출되면 안 됨",
    )

    assert result["mode"] == "answer"
    assert "댓글이 없습니다" in result["answer"]
    assert [s["title"] for s in result["sources"]] == [target["title"]]


def test_named_post_body_summary_uses_body_only(db):
    target = add_post(
        "본문 요약 대상 글", [("본문", [1.0, 0.0])], body="본문 고유 내용입니다."
    )
    repo.add_comment(
        post_id=target["id"], author="student04", body="댓글 고유 내용입니다."
    )

    prompts = []

    def fake_chat(messages, **kw):
        prompts.append(messages[1]["content"])
        return "본문 요약"

    result = answer.answer_question(
        "본문 요약 대상 글 이라는 게시글 본문 요약해줘",
        embed_fn=fake_embed([1.0, 0.0]),
        chat_fn=fake_chat,
    )

    assert result["answer"] == "본문 요약"
    assert [s["title"] for s in result["sources"]] == [target["title"]]
    assert "본문 고유 내용입니다" in prompts[0]
    assert "댓글 고유 내용입니다" not in prompts[0]


def test_named_post_all_summary_includes_body_and_comments(db):
    target = add_post(
        "전체 요약 대상 글", [("본문", [1.0, 0.0])], body="본문 고유 내용입니다."
    )
    repo.add_comment(
        post_id=target["id"], author="student04", body="댓글 고유 내용입니다."
    )

    prompts = []

    def fake_chat(messages, **kw):
        prompts.append(messages[1]["content"])
        return "전체 요약"

    result = answer.answer_question(
        "전체 요약 대상 글 이라는 게시글 요약해줘",
        embed_fn=fake_embed([1.0, 0.0]),
        chat_fn=fake_chat,
    )

    assert result["answer"] == "전체 요약"
    assert "본문 고유 내용입니다" in prompts[0]
    assert "댓글 고유 내용입니다" in prompts[0]


def test_comments_scope_strips_post_section(db):
    post = repo.create_post(title="요약 대상", body="본문 고유", author="a", tags=[])
    repo.add_comment(post_id=post["id"], author="b", body="댓글 고유")
    post = repo.get_post(post["id"])
    raw = "[글 요약]\n본문 요약\n\n[댓글 요약]\n댓글 요약"

    result = summary.summarize(post, scope="comments", chat_fn=lambda *a, **kw: raw)

    assert result == "댓글 요약"


def test_post_scope_strips_comment_section(db):
    post = repo.create_post(title="요약 대상", body="본문 고유", author="a", tags=[])
    raw = "[글 요약]\n본문 요약\n\n[댓글 요약]\n댓글 요약"

    result = summary.summarize(post, scope="post", chat_fn=lambda *a, **kw: raw)

    assert result == "본문 요약"


def test_all_scope_keeps_both_sections(db):
    post = repo.create_post(title="요약 대상", body="본문 고유", author="a", tags=[])
    repo.add_comment(post_id=post["id"], author="b", body="댓글 고유")
    raw = "[글 요약]\n본문 요약\n\n[댓글 요약]\n댓글 요약"

    result = summary.summarize(post, scope="all", chat_fn=lambda *a, **kw: raw)

    assert "본문 요약" in result
    assert "댓글 요약" in result


def test_answer_packages_multiple_chunks_and_dedupes_sources(monkeypatch, db):
    monkeypatch.setattr(config, "RAG_PACKAGING", "adaptive")
    add_post(
        "A",
        [("a1", [1.0, 0.0]), ("a2", [0.99, 0.01]), ("a3", [0.98, 0.02])],
    )
    prompts = []

    def fake_chat(messages, **kw):
        prompts.append(messages[1]["content"])
        return '{"status": "answer", "used_refs": [1], "answer": "답"}'

    result = answer.answer_question(
        "질문", embed_fn=fake_embed([1.0, 0.0]), chat_fn=fake_chat
    )

    assert "a1" in prompts[0]
    assert "a2" in prompts[0]
    assert "a3" in prompts[0]
    assert [s["title"] for s in result["sources"]] == ["A"]


def test_answer_mmr_uses_multiple_posts(monkeypatch, db):
    monkeypatch.setattr(config, "RAG_PACKAGING", "mmr")
    add_post("A", [("a1", [1.0, 0.0])])
    add_post("B", [("b1", [0.9, 0.1])])
    prompts = []

    def fake_chat(messages, **kw):
        prompts.append(messages[1]["content"])
        return '{"status": "answer", "used_refs": [1], "answer": "답"}'

    result = answer.answer_question(
        "질문", embed_fn=fake_embed([1.0, 0.0]), chat_fn=fake_chat
    )

    assert "a1" in prompts[0]
    assert "b1" in prompts[0]
    assert [s["title"] for s in result["sources"]] == ["A"]


def test_answer_returns_sources_above_threshold(db):
    add_post("A", [("a1", [1.0, 0.0])])

    result = answer.answer_question(
        "질문",
        embed_fn=fake_embed([1.0, 0.0]),
        chat_fn=lambda messages, **kw: "답변입니다 [참고 1]",
    )

    assert result["mode"] == "answer"
    assert result["answer"] == "답변입니다 [참고 1]"
    assert len(result["sources"]) == 1
    assert result["sources"][0]["title"] == "A"


def test_answer_insufficient_below_threshold(db):
    add_post("A", [("a1", [0.0, 1.0])])
    called = []

    result = answer.answer_question(
        "질문",
        embed_fn=fake_embed([1.0, 0.0]),
        chat_fn=lambda *a, **kw: called.append(1) or "x",
    )

    assert result["mode"] == "insufficient"
    assert result["sources"] == []
    assert [r["title"] for r in result["related"]] == ["A"]
    assert called == []


def test_answer_parses_json_used_refs(db):
    add_post("A", [("a1", [1.0, 0.0])])

    result = answer.answer_question(
        "질문",
        embed_fn=fake_embed([1.0, 0.0]),
        chat_fn=lambda *a, **kw: '{"used_refs": [1], "answer": "근거 기반 답변"}',
    )

    assert result["mode"] == "answer"
    assert result["answer"] == "근거 기반 답변"
    assert len(result["sources"]) == 1


def test_answer_json_empty_refs_is_insufficient(db):
    add_post("A", [("a1", [1.0, 0.0])])

    result = answer.answer_question(
        "질문",
        embed_fn=fake_embed([1.0, 0.0]),
        chat_fn=lambda *a, **kw: '{"used_refs": [], "answer": "모르겠습니다"}',
    )

    assert result["mode"] == "insufficient"
    assert result["sources"] == []
    assert result["answer"] == "모르겠습니다"


def test_answer_filters_out_of_range_refs(db):
    add_post("A", [("a1", [1.0, 0.0])])

    result = answer.answer_question(
        "질문",
        embed_fn=fake_embed([1.0, 0.0]),
        chat_fn=lambda *a, **kw: '{"used_refs": [1, 9], "answer": "답"}',
    )

    assert len(result["sources"]) == 1


def test_answer_parses_json_in_fences(db):
    add_post("A", [("a1", [1.0, 0.0])])

    result = answer.answer_question(
        "질문",
        embed_fn=fake_embed([1.0, 0.0]),
        chat_fn=lambda *a, **kw: '```json\n{"used_refs": [1], "answer": "답"}\n```',
    )

    assert result["mode"] == "answer"
    assert result["answer"] == "답"


def test_answer_uses_only_selected_sources(db):
    add_post("A", [("a1", [1.0, 0.0])])
    add_post("B", [("b1", [0.9, 0.1])])

    result = answer.answer_question(
        "질문",
        embed_fn=fake_embed([1.0, 0.0]),
        chat_fn=lambda *a, **kw: '{"used_refs": [2], "answer": "B 근거"}',
    )

    assert [s["title"] for s in result["sources"]] == ["B"]


def test_answer_partial_keeps_sources_and_related(db):
    add_post("A", [("a1", [1.0, 0.0])])

    result = answer.answer_question(
        "질문",
        embed_fn=fake_embed([1.0, 0.0]),
        chat_fn=lambda *a, **kw: (
            '{"status": "partial", "used_refs": [1], '
            '"answer": "게시판에 목록은 없지만 관련 경험이 있습니다."}'
        ),
    )

    assert result["mode"] == "partial"
    assert len(result["sources"]) == 1
    assert len(result["related"]) == 1
    assert result["related"][0]["title"] == "A"


def test_answer_insufficient_keeps_related(db):
    add_post("A", [("a1", [1.0, 0.0])])

    result = answer.answer_question(
        "질문",
        embed_fn=fake_embed([1.0, 0.0]),
        chat_fn=lambda *a, **kw: (
            '{"status": "none", "used_refs": [], '
            '"answer": "게시판에서 근거를 찾지 못했습니다"}'
        ),
    )

    assert result["mode"] == "insufficient"
    assert result["sources"] == []
    assert len(result["related"]) == 1
    assert result["related"][0]["title"] == "A"


def test_answer_infers_status_when_missing(db):
    add_post("A", [("a1", [1.0, 0.0])])

    result = answer.answer_question(
        "질문",
        embed_fn=fake_embed([1.0, 0.0]),
        chat_fn=lambda *a, **kw: '{"used_refs": [1], "answer": "답"}',
    )

    assert result["mode"] == "answer"


def test_parse_output_normalizes_invalid_status():
    status, used, text = answer._parse_output(
        '{"status": "weird", "used_refs": [1], "answer": "x"}'
    )
    assert status == "answer"
    assert used == [1]
    assert text == "x"


def test_empty_answer_is_insufficient(db):
    add_post("A", [("a1", [1.0, 0.0])])

    result = answer.answer_question(
        "질문",
        embed_fn=fake_embed([1.0, 0.0]),
        chat_fn=lambda *a, **kw: '{"status": "answer", "used_refs": [1], "answer": ""}',
    )

    assert result["mode"] == "insufficient"
    assert result["sources"] == []


def test_grading_sends_only_direct_refs(db, monkeypatch):
    add_post("정답 글", [("a1", [1.0, 0.0])])
    add_post("사례 글", [("b1", [0.9, 0.1])])
    monkeypatch.setattr(config, "RAG_GRADE", "on")

    captured = {}

    def grade_fn(messages, **kw):
        return '{"direct": [1], "case": [2]}'

    def chat_fn(messages, **kw):
        captured["prompt"] = messages[1]["content"]
        return '{"status": "answer", "used_refs": [1], "answer": "답"}'

    result = answer.answer_question(
        "질문",
        embed_fn=fake_embed([1.0, 0.0]),
        grade_fn=grade_fn,
        chat_fn=chat_fn,
    )

    assert "정답 글" in captured["prompt"]
    assert "사례 글" not in captured["prompt"]
    assert [s["title"] for s in result["sources"]] == ["정답 글"]
    assert [c["title"] for c in result["cases"]] == ["사례 글"]


def test_grading_no_direct_returns_partial(db, monkeypatch):
    add_post("사례 글", [("a1", [1.0, 0.0])])
    monkeypatch.setattr(config, "RAG_GRADE", "on")
    called = []

    def grade_fn(messages, **kw):
        return '{"direct": [], "case": [1]}'

    def chat_fn(*args, **kw):
        called.append(1)
        return "x"

    result = answer.answer_question(
        "질문",
        embed_fn=fake_embed([1.0, 0.0]),
        grade_fn=grade_fn,
        chat_fn=chat_fn,
    )

    assert result["mode"] == "partial"
    assert result["sources"] == []
    assert len(result["cases"]) == 1
    assert called == []


def test_grading_off_uses_all_refs(db, monkeypatch):
    add_post("A", [("a1", [1.0, 0.0])])
    add_post("B", [("b1", [0.9, 0.1])])
    monkeypatch.setattr(config, "RAG_GRADE", "off")

    captured = {}

    def grade_fn(*args, **kw):
        raise AssertionError("grade should not be called")

    def chat_fn(messages, **kw):
        captured["prompt"] = messages[1]["content"]
        return '{"status": "answer", "used_refs": [1, 2], "answer": "답"}'

    result = answer.answer_question(
        "질문",
        embed_fn=fake_embed([1.0, 0.0]),
        grade_fn=grade_fn,
        chat_fn=chat_fn,
    )

    assert "A" in captured["prompt"] and "B" in captured["prompt"]
    assert result["cases"] == []


def test_api_grading(client, monkeypatch):
    add_post("정답 글", [("a1", [1.0, 0.0])])
    add_post("사례 글", [("b1", [0.9, 0.1])])
    monkeypatch.setattr(config, "RAG_GRADE", "on")
    monkeypatch.setattr(llm, "embed", lambda texts: [[1.0, 0.0] for _ in texts])

    def fake_chat(messages, **kw):
        if "검색 결과를 분류" in messages[0]["content"]:
            return '{"direct": [1], "case": [2]}'
        return '{"status": "answer", "used_refs": [1], "answer": "답"}'

    monkeypatch.setattr(llm, "chat", fake_chat)

    data = client.post("/api/rag/ask", json={"question": "질문"}).get_json()

    assert data["mode"] == "answer"
    assert [s["title"] for s in data["sources"]] == ["정답 글"]
    assert [c["title"] for c in data["cases"]] == ["사례 글"]


def test_answer_refusal_is_normalized(db):
    add_post("A", [("a1", [1.0, 0.0])])

    result = answer.answer_question(
        "질문",
        embed_fn=fake_embed([1.0, 0.0]),
        chat_fn=lambda *a, **kw: "게시판에서 근거를 찾지 못했습니다.",
    )

    assert result["mode"] == "insufficient"
    assert result["sources"] == []
    assert len(result["related"]) == 1


def test_answer_without_citation_is_insufficient(db):
    add_post("A", [("a1", [1.0, 0.0])])

    result = answer.answer_question(
        "질문",
        embed_fn=fake_embed([1.0, 0.0]),
        chat_fn=lambda *a, **kw: "그냥 답변",
    )

    assert result["mode"] == "insufficient"
    assert result["sources"] == []
    assert len(result["related"]) == 1


def test_answer_empty_db(db):
    result = answer.answer_question(
        "질문",
        embed_fn=fake_embed([1.0, 0.0]),
        chat_fn=lambda *a, **kw: "x",
    )

    assert result["mode"] == "insufficient"
    assert result["sources"] == []
    assert result["related"] == []


def test_api_requires_question(client):
    assert client.post("/api/rag/ask", json={}).status_code == 400


def test_api_returns_answer(client, monkeypatch):
    add_post("API 글", [("a1", [1.0, 0.0])])
    monkeypatch.setattr(llm, "embed", lambda texts: [[1.0, 0.0] for _ in texts])
    monkeypatch.setattr(llm, "chat", lambda messages, **kw: "API 답변 [참고 1]")

    res = client.post("/api/rag/ask", json={"question": "질문"})

    assert res.status_code == 200
    data = res.get_json()
    assert data["mode"] == "answer"
    assert data["sources"][0]["title"] == "API 글"


def test_api_partial_includes_related(client, monkeypatch):
    add_post("API 글", [("a1", [1.0, 0.0])])
    monkeypatch.setattr(llm, "embed", lambda texts: [[1.0, 0.0] for _ in texts])
    monkeypatch.setattr(
        llm,
        "chat",
        lambda messages, **kw: '{"status": "partial", "used_refs": [1], "answer": "관련만"}',
    )

    data = client.post("/api/rag/ask", json={"question": "질문"}).get_json()

    assert data["mode"] == "partial"
    assert data["sources"]
    assert data["related"]


def test_api_insufficient(client, monkeypatch):
    add_post("API 글", [("a1", [0.0, 1.0])])
    monkeypatch.setattr(llm, "embed", lambda texts: [[1.0, 0.0] for _ in texts])

    data = client.post("/api/rag/ask", json={"question": "질문"}).get_json()

    assert data["mode"] == "insufficient"
    assert data["sources"] == []
    assert [r["title"] for r in data["related"]] == ["API 글"]


def test_summary_scope_from_question():
    assert summary.scope_from_question("이 글 댓글 요약해줘") == "comments"
    assert summary.scope_from_question("이 글 본문 요약해줘") == "post"
    assert summary.scope_from_question("본문과 댓글 요약해줘") == "all"
    assert summary.scope_from_question("이 글 요약해줘") == "all"


def test_group_posts_keeps_best_chunk_per_post():
    chunks = [
        {"post_id": "p1", "score": 0.5, "text": "low"},
        {"post_id": "p1", "score": 0.9, "text": "high"},
        {"post_id": "p2", "score": 0.7, "text": "other"},
    ]

    result = retriever.group_posts(chunks, k=2)

    assert [item["post_id"] for item in result] == ["p1", "p2"]
    assert result[0]["score"] == 0.9
    assert result[0]["text"] == "high"
