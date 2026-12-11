from types import SimpleNamespace

import httpx
import pytest
from openai import AuthenticationError, RateLimitError, APITimeoutError, APIConnectionError, BadRequestError

from app.llm import AIError, AIService


@pytest.mark.parametrize('error,status', [
    (AuthenticationError('secret', response=httpx.Response(401, request=httpx.Request('POST', 'https://example.com')), body=None), 503),
    (RateLimitError('secret', response=httpx.Response(429, request=httpx.Request('POST', 'https://example.com')), body=None), 429),
    (APITimeoutError(request=httpx.Request('POST', 'https://example.com')), 504),
    (APIConnectionError(request=httpx.Request('POST', 'https://example.com')), 503),
    (BadRequestError('secret', response=httpx.Response(400, request=httpx.Request('POST', 'https://example.com')), body=None), 502),
])
def test_safe_ai_errors(error, status):
    service = object.__new__(AIService)
    def fail(**kwargs):
        raise error
    with pytest.raises(AIError) as caught:
        service.call(fail)
    assert caught.value.status == status
    assert 'secret' not in str(caught.value)


def test_summary_limits_input_and_incomplete_response():
    import tiktoken
    service = object.__new__(AIService)
    service.model = 'test'
    seen = {}
    def respond(**kwargs):
        seen.update(kwargs)
        return SimpleNamespace(status='completed', output_text='핵심 요약')
    service.client = SimpleNamespace(responses=SimpleNamespace(create=respond))
    result = service.summarize('긴 댓글 🏠 ' * 5000)
    assert result['truncated'] is True
    assert len(tiktoken.get_encoding('cl100k_base').encode(seen['input'])) <= 6000
    assert seen['max_output_tokens'] == 600
    assert seen['reasoning'] == {'effort': 'none'}
    service.client.responses.create = lambda **kwargs: SimpleNamespace(status='incomplete', output_text='부분 답변')
    with pytest.raises(AIError):
        service.summarize('짧은 글')


def test_missing_key_and_embedding_model_validation():
    with pytest.raises(AIError):
        AIService({})
    with pytest.raises(AIError):
        AIService({'OPENAI_API_KEY': 'test', 'OPENAI_EMBEDDING_MODEL': 'unsupported'})
