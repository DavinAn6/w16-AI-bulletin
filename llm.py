"""모든 LLM 호출의 단일 통로. 모델 교체는 이 파일에서만."""

import hashlib
import math

from openai import OpenAI

import config

_client = None
MOCK_DIM = 16


def _get_client():
    global _client
    if _client is None:
        _client = OpenAI(api_key=config.LLM_API_KEY, base_url=config.LLM_BASE_URL)
    return _client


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

    resp = _get_client().embeddings.create(
        model=model or config.EMBED_MODEL,
        input=texts,
    )
    return [_l2(item.embedding) for item in resp.data]


def chat(messages, *, model=None, **kwargs):
    if config.MOCK_LLM:
        return "[MOCK] LLM 응답"

    if config.LLM_NO_THINK and "reasoning_effort" not in kwargs:
        kwargs["reasoning_effort"] = "none"

    resp = _get_client().chat.completions.create(
        model=model or config.LLM_MODEL,
        messages=messages,
        **kwargs,
    )
    return resp.choices[0].message.content
