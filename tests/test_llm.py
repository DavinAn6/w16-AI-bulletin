"""LLM 단일 통로: 임베딩 정규화·결정성·mock."""

import pytest

import config
import llm


@pytest.fixture()
def mock_llm(monkeypatch):
    monkeypatch.setattr(config, "MOCK_LLM", True)


def test_embed_returns_one_vector_per_input(mock_llm):
    vectors = llm.embed(["a", "b", "c"])
    assert len(vectors) == 3


def test_embed_vectors_are_l2_normalized(mock_llm):
    for vec in llm.embed(["문맥 교환", "chunk size"]):
        assert abs(sum(x * x for x in vec) - 1.0) < 1e-6


def test_embed_is_deterministic(mock_llm):
    assert llm.embed(["같은 문장"]) == llm.embed(["같은 문장"])


def test_embed_empty_input(mock_llm):
    assert llm.embed([]) == []


def test_chat_mock_returns_text(mock_llm):
    assert isinstance(llm.chat([{"role": "user", "content": "안녕"}]), str)


def test_chat_disables_thinking_by_default(monkeypatch):
    captured = {}

    class Completions:
        def create(self, **kwargs):
            captured.update(kwargs)

            class Message:
                content = "ok"

            class Choice:
                message = Message()
                finish_reason = "stop"

            class Response:
                choices = [Choice()]

            return Response()

    class FakeClient:
        class chat:
            completions = Completions()

    monkeypatch.setattr(config, "MOCK_LLM", False)
    monkeypatch.setattr(config, "LLM_NO_THINK", True)
    monkeypatch.setattr(llm, "_get_client", lambda: FakeClient())

    assert llm.chat([{"role": "user", "content": "hi"}]) == "ok"
    assert captured["reasoning_effort"] == "none"


def test_chat_keeps_caller_reasoning_effort(monkeypatch):
    captured = {}

    class Completions:
        def create(self, **kwargs):
            captured.update(kwargs)

            class Message:
                content = "ok"

            class Choice:
                message = Message()
                finish_reason = "stop"

            class Response:
                choices = [Choice()]

            return Response()

    class FakeClient:
        class chat:
            completions = Completions()

    monkeypatch.setattr(config, "MOCK_LLM", False)
    monkeypatch.setattr(config, "LLM_NO_THINK", True)
    monkeypatch.setattr(llm, "_get_client", lambda: FakeClient())

    llm.chat([{"role": "user", "content": "hi"}], reasoning_effort="low")
    assert captured["reasoning_effort"] == "low"


def test_chat_resolves_default_model(monkeypatch):
    captured = {}

    class Completions:
        def create(self, **kwargs):
            captured.update(kwargs)

            class Message:
                content = "ok"

            class Choice:
                message = Message()

            class Response:
                choices = [Choice()]

            return Response()

    class FakeClient:
        class chat:
            completions = Completions()

    monkeypatch.setattr(config, "MOCK_LLM", False)
    monkeypatch.setattr(config, "LLM_NO_THINK", True)
    monkeypatch.setattr(config, "LLM_MODEL", "test-chat-model")
    monkeypatch.setattr(llm, "_get_client", lambda: FakeClient())

    llm.chat([{"role": "user", "content": "hi"}], model="default")

    assert captured["model"] == "test-chat-model"


def test_chat_wraps_provider_errors(monkeypatch):
    from openai import OpenAIError

    class Completions:
        def create(self, **kwargs):
            raise OpenAIError("provider down")

    class FakeClient:
        class chat:
            completions = Completions()

    monkeypatch.setattr(config, "MOCK_LLM", False)
    monkeypatch.setattr(llm, "_get_client", lambda: FakeClient())

    with pytest.raises(llm.LLMError):
        llm.chat([{"role": "user", "content": "hi"}])


def test_embed_wraps_provider_errors(monkeypatch):
    from openai import OpenAIError

    class Embeddings:
        def create(self, **kwargs):
            raise OpenAIError("embedding down")

    class FakeClient:
        embeddings = Embeddings()

    monkeypatch.setattr(config, "MOCK_LLM", False)
    monkeypatch.setattr(llm, "_get_client", lambda: FakeClient())

    with pytest.raises(llm.LLMError):
        llm.embed(["text"])


def test_chat_tools_wraps_provider_errors(monkeypatch):
    from openai import OpenAIError

    class Completions:
        def create(self, **kwargs):
            raise OpenAIError("tool model down")

    class FakeClient:
        class chat:
            completions = Completions()

    monkeypatch.setattr(config, "MOCK_LLM", False)
    monkeypatch.setattr(llm, "_get_client", lambda: FakeClient())

    with pytest.raises(llm.LLMError):
        llm.chat_tools([{"role": "user", "content": "q"}], [])
