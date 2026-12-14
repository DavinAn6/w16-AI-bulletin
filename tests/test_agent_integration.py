"""Agent end-to-end integration with real tools and fake LLM."""

import json

import pytest

import agent.runlog
import llm
import repo


@pytest.fixture(autouse=True)
def clear_runlog():
    agent.runlog.clear()
    yield
    agent.runlog.clear()


def add_post(title, tags, vector, body="본문"):
    post = repo.create_post(title=title, body=body, author="a", tags=tags)
    repo.replace_chunks(
        post["id"],
        [
            {
                "text": body,
                "embedding": vector,
                "model": "test",
                "source_type": "post",
            }
        ],
    )
    return post


def tool_call(name, arguments, call_id="call-1"):
    return {
        "role": "assistant",
        "content": "",
        "tool_calls": [
            {
                "id": call_id,
                "type": "function",
                "function": {
                    "name": name,
                    "arguments": json.dumps(arguments, ensure_ascii=False),
                },
            }
        ],
    }


def final(text):
    return {"role": "assistant", "content": text}


def test_agent_listing_returns_real_sources(client, monkeypatch):
    add_post("RAG 글", ["rag"], [1.0, 0.0])
    add_post("OS 글", ["os"], [0.0, 1.0])
    responses = [
        tool_call("search_posts", {"tag": "rag", "days": 7}),
        final("이번 주 RAG 글은 1개입니다."),
    ]
    monkeypatch.setattr(
        llm,
        "chat_tools",
        lambda messages, tools, *, model=None, allow_tools=True, **kwargs: responses.pop(
            0
        ),
    )

    res = client.post(
        "/api/agent/run",
        json={"intent": "auto", "question": "이번 주 RAG 관련 글 있어?"},
    )

    data = res.get_json()
    assert res.status_code == 200
    assert data["status"] == "answer"
    assert data["tools_used"] == ["search_posts"]
    assert data["result"]["sources"][0]["title"] == "RAG 글"
    assert data["result"]["related"][0]["post_id"] == data["result"]["sources"][0][
        "post_id"
    ]
    assert data["result"]["max_score"] == 0.0


def test_post_summary_needs_choice_then_selection(client, monkeypatch):
    first = add_post("RAG 글 A", ["rag"], [1.0, 0.0])
    add_post("RAG 글 B", ["rag"], [1.0, 0.0])
    monkeypatch.setattr(
        llm,
        "embed",
        lambda texts: [[1.0, 0.0] for _ in texts],
    )

    res = client.post(
        "/api/agent/run",
        json={"intent": "post_summary", "question": "RAG 글 요약해줘"},
    )
    data = res.get_json()

    assert res.status_code == 200
    assert data["status"] == "partial"
    assert data["stop_reason"] == "needs_choice"
    assert data["result"]["needs_choice"] is True
    assert len(data["result"]["candidates"]) == 2
    assert data["tools_used"] == ["search_posts"]

    monkeypatch.setattr(
        llm,
        "chat",
        lambda messages, **kwargs: "선택한 글 요약",
    )
    res = client.post(
        "/api/agent/run",
        json={
            "intent": "post_summary",
            "question": "RAG 글 요약해줘",
            "post_id": first["id"],
        },
    )
    data = res.get_json()

    assert res.status_code == 200
    assert data["status"] == "answer"
    assert data["result"]["answer"] == "선택한 글 요약"
    assert data["result"]["sources"][0]["post_id"] == first["id"]
    assert data["tools_used"] == ["summarize_thread"]


def test_writing_check_uses_real_tools(client, monkeypatch):
    add_post("RAG 글", ["rag"], [1.0, 0.0], body="RAG 본문")
    monkeypatch.setattr(
        llm,
        "embed",
        lambda texts: [[1.0, 0.0] for _ in texts],
    )
    responses = [
        '{"titles": ["새 RAG 글"]}',
        '{"tags": ["rag"]}',
    ]
    monkeypatch.setattr(llm, "chat", lambda messages, **kwargs: responses.pop(0))

    res = client.post(
        "/api/agent/run",
        json={
            "intent": "writing_check",
            "draft": {"title": "RAG 글", "body": "RAG 본문"},
        },
    )
    data = res.get_json()

    assert res.status_code == 200
    assert data["status"] == "answer"
    assert data["result"]["duplicate"]["level"] == "duplicate"
    assert data["result"]["titles"] == ["새 RAG 글"]
    assert data["result"]["tags"] == ["rag"]
    assert data["tools_used"] == [
        "detect_duplicate",
        "suggest_title",
        "suggest_tags",
    ]

    saved = client.post(
        "/api/posts",
        json={
            "title": data["result"]["titles"][0],
            "body": "RAG 본문",
            "author": "a",
            "tags": data["result"]["tags"],
        },
    )
    assert saved.status_code == 201
    assert saved.get_json()["tags"] == ["rag"]
