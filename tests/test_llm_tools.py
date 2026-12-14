"""LLM native function calling adapter."""

from types import SimpleNamespace

import config
import llm


def fake_client(captured, *, content=None, tool_calls=None):
    class Completions:
        def create(self, **kwargs):
            captured.update(kwargs)
            message = SimpleNamespace(content=content, tool_calls=tool_calls)
            return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    class Chat:
        completions = Completions()

    return SimpleNamespace(chat=Chat())


def test_chat_tools_passes_tools_and_normalizes(monkeypatch):
    captured = {}
    tool_calls = [
        SimpleNamespace(
            id="call-1",
            function=SimpleNamespace(
                name="search_posts",
                arguments='{"query": "RAG"}',
            ),
        )
    ]
    monkeypatch.setattr(config, "MOCK_LLM", False)
    monkeypatch.setattr(config, "LLM_NO_THINK", True)
    monkeypatch.setattr(
        llm,
        "_get_client",
        lambda: fake_client(captured, tool_calls=tool_calls),
    )

    message = llm.chat_tools(
        [{"role": "user", "content": "RAG 찾아줘"}],
        [{"type": "function", "function": {"name": "search_posts"}}],
    )

    assert captured["tool_choice"] == "auto"
    assert captured["tools"][0]["function"]["name"] == "search_posts"
    assert captured["reasoning_effort"] == "none"
    assert message == {
        "role": "assistant",
        "content": "",
        "tool_calls": [
            {
                "id": "call-1",
                "type": "function",
                "function": {
                    "name": "search_posts",
                    "arguments": '{"query": "RAG"}',
                },
            }
        ],
    }


def test_chat_tools_finalize_omits_tools(monkeypatch):
    captured = {}
    monkeypatch.setattr(config, "MOCK_LLM", False)
    monkeypatch.setattr(config, "LLM_NO_THINK", True)
    monkeypatch.setattr(
        llm,
        "_get_client",
        lambda: fake_client(captured, content="최종 답"),
    )

    message = llm.chat_tools(
        [{"role": "user", "content": "q"}],
        [],
        allow_tools=False,
    )

    assert "tools" not in captured
    assert "tool_choice" not in captured
    assert message == {"role": "assistant", "content": "최종 답"}


def test_chat_tools_mock(monkeypatch):
    monkeypatch.setattr(config, "MOCK_LLM", True)

    message = llm.chat_tools([{"role": "user", "content": "q"}], [])

    assert message["tool_calls"] == []
    assert "[MOCK]" in message["content"]


def test_chat_tools_resolves_default_model(monkeypatch):
    captured = {}
    monkeypatch.setattr(config, "MOCK_LLM", False)
    monkeypatch.setattr(config, "LLM_NO_THINK", True)
    monkeypatch.setattr(config, "LLM_MODEL", "test-chat-model")
    monkeypatch.setattr(
        llm,
        "_get_client",
        lambda: fake_client(captured, content="ok"),
    )

    llm.chat_tools(
        [{"role": "user", "content": "q"}],
        [],
        model="default",
    )

    assert captured["model"] == "test-chat-model"
