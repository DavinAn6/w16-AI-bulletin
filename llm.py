"""모든 LLM 호출의 단일 통로. 모델 교체는 이 파일에서만."""

import hashlib
import math

from openai import OpenAI, OpenAIError

import config

_client = None
MOCK_DIM = 16


def _get_client():
    global _client
    if _client is None:
        _client = OpenAI(api_key=config.LLM_API_KEY, base_url=config.LLM_BASE_URL)
    return _client


class LLMError(Exception):
    """LLM 제공자/업스트림 오류. 원문 예외는 호출자에게 노출하지 않는다."""


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except OpenAIError as exc:
        raise LLMError("LLM request failed") from exc


def _l2(vec):
    norm = math.sqrt(sum(x * x for x in vec))
    return [x / norm for x in vec] if norm else vec


def _mock_vector(text):
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return _l2([(b / 255.0) * 2 - 1 for b in digest[:MOCK_DIM]])


def embed(texts, *, model=None):
    """텍스트 목록 → L2 정규화된 벡터 목록."""
    texts = list(texts)
    if not texts:
        return []
    if config.MOCK_LLM:
        return [_mock_vector(t) for t in texts]

    resp = _call(
        _get_client().embeddings.create,
        model=model or config.EMBED_MODEL,
        input=texts,
    )
    return [_l2(item.embedding) for item in resp.data]


def chat(messages, *, model=None, **kwargs):
    if config.MOCK_LLM:
        return "[MOCK] LLM 응답"

    if config.LLM_NO_THINK and "reasoning_effort" not in kwargs:
        kwargs["reasoning_effort"] = "none"

    model = config.LLM_MODEL if model in (None, "default") else model
    resp = _call(
        _get_client().chat.completions.create,
        model=model,
        messages=messages,
        **kwargs,
    )
    return resp.choices[0].message.content


def _assistant_message(message):
    content = getattr(message, "content", None) or ""
    calls = []
    for call in getattr(message, "tool_calls", None) or []:
        function = getattr(call, "function", None)
        calls.append(
            {
                "id": getattr(call, "id", None),
                "type": "function",
                "function": {
                    "name": getattr(function, "name", ""),
                    "arguments": getattr(function, "arguments", "{}"),
                },
            }
        )

    result = {"role": "assistant", "content": content}
    if calls:
        result["tool_calls"] = calls
    return result


def chat_tools(messages, tools, *, model=None, allow_tools=True, **kwargs):
    """Native function calling. tool_calls를 정규화한 assistant message를 반환."""
    if config.MOCK_LLM:
        return {
            "role": "assistant",
            "content": "[MOCK] LLM 응답",
            "tool_calls": [],
        }

    if config.LLM_NO_THINK and "reasoning_effort" not in kwargs:
        kwargs["reasoning_effort"] = "none"

    kwargs["model"] = config.LLM_MODEL if model in (None, "default") else model
    kwargs["messages"] = messages
    if allow_tools and tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"

    resp = _call(_get_client().chat.completions.create, **kwargs)
    return _assistant_message(resp.choices[0].message)
