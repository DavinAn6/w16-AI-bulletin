"""LLM tool selector → Agent Selection."""

from agent.selector import LlmToolSelector


def test_select_maps_tool_calls():
    captured = {}

    def fake_chat_tools(messages, tools, *, model=None, allow_tools=True):
        captured.update(
            {
                "messages": messages,
                "tools": tools,
                "model": model,
                "allow_tools": allow_tools,
            }
        )
        return {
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

    selector = LlmToolSelector(chat_tools=fake_chat_tools)
    selection = selector.select([{"role": "user", "content": "q"}], [], model="default")

    assert captured["allow_tools"] is True
    assert captured["model"] == "default"
    assert selection.final is None
    assert selection.tool_calls[0].name == "search_posts"
    assert selection.tool_calls[0].arguments == {"query": "RAG"}
    assert selection.tool_calls[0].id == "call-1"
    assert selection.assistant_message["tool_calls"][0]["id"] == "call-1"


def test_select_maps_final_text():
    selector = LlmToolSelector(
        chat_tools=lambda *args, **kwargs: {
            "role": "assistant",
            "content": "최종 답",
        }
    )

    selection = selector.select([], [])

    assert selection.tool_calls == []
    assert selection.final == "최종 답"


def test_finalize_omits_tools():
    captured = {}

    def fake_chat_tools(messages, tools, *, model=None, allow_tools=True):
        captured.update({"allow_tools": allow_tools, "tools": tools})
        return {"role": "assistant", "content": "마무리"}

    selector = LlmToolSelector(chat_tools=fake_chat_tools)
    selection = selector.finalize([], model="default")

    assert captured == {"allow_tools": False, "tools": []}
    assert selection.final == "마무리"


def test_select_handles_malformed_arguments():
    selector = LlmToolSelector(
        chat_tools=lambda *args, **kwargs: {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call-1",
                    "function": {"name": "get_post", "arguments": "not json"},
                }
            ],
        }
    )

    selection = selector.select([], [])

    assert selection.tool_calls[0].name == "get_post"
    assert selection.tool_calls[0].arguments == {}
