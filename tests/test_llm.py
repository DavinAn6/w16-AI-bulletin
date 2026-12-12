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


def test_text_generation_maps_provider_output_and_rejects_incomplete_response():
    service = object.__new__(AIService)
    service.model = 'test'
    seen = {}
    def respond(**kwargs):
        seen.update(kwargs)
        return SimpleNamespace(status='completed', output_text='핵심 요약')
    service.client = SimpleNamespace(responses=SimpleNamespace(create=respond))
    result = service.generate_text('일반 지침', '입력', max_output_tokens=600)
    assert result == '핵심 요약'
    assert seen['instructions'] == '일반 지침' and seen['input'] == '입력'
    assert seen['max_output_tokens'] == 600
    assert seen['reasoning'] == {'effort': 'none'}
    service.client.responses.create = lambda **kwargs: SimpleNamespace(status='incomplete', output_text='부분 답변')
    with pytest.raises(AIError):
        service.generate_text('지침', '입력', max_output_tokens=600)


def test_missing_key_and_embedding_model_validation():
    with pytest.raises(AIError):
        AIService({})
    service = AIService({'OPENAI_API_KEY': 'test', 'OPENAI_EMBEDDING_MODEL': 'unsupported'})
    with pytest.raises(AIError):
        service.embed(['test'])
    with pytest.raises(AIError):
        service.embed_query('test')


def test_structured_generation_owns_langchain_call_not_feature_policy():
    import json
    from langchain_core.messages import AIMessage
    from langchain_core.runnables import RunnableLambda
    from langchain_core.prompts import ChatPromptTemplate
    service = object.__new__(AIService)
    service.model = 'test'
    seen = {}
    expected = {'answer': '근거 부족', 'insufficient_evidence': True, 'citations': []}
    response = {'raw': AIMessage(content='', response_metadata={'status': 'completed'}),
                'parsed': expected, 'parsing_error': None}
    class Model:
        def with_structured_output(self, schema, **kwargs):
            seen.update(schema=schema, **kwargs)
            def respond(prompt):
                seen['messages'] = prompt.to_messages()
                return response
            return RunnableLambda(respond)
    service.chat_model = Model()
    prompt = ChatPromptTemplate.from_messages([('system', '일반 지침'), ('human', '{payload}')])
    schema = {'title': 'test', 'type': 'object', 'properties': {}}
    values = {'payload': json.dumps({'input': 'test'})}
    assert service.generate_structured(prompt, values, schema, max_output_tokens=1200) == expected
    assert json.loads(seen['messages'][1].content) == {'input': 'test'}
    assert seen['messages'][0].content == '일반 지침'
    assert seen['strict'] is True and seen['include_raw'] is True
    assert seen['method'] == 'json_schema'
    assert seen['schema'] == schema and seen['max_tokens'] == 1200
    response['parsing_error'] = ValueError('invalid output')
    with pytest.raises(AIError):
        service.generate_structured(prompt, values, schema, max_output_tokens=1200)
    response['parsing_error'] = None
    response['raw'] = AIMessage(content='', response_metadata={'status': 'incomplete'})
    with pytest.raises(AIError):
        service.generate_structured(prompt, values, schema, max_output_tokens=1200)


def test_rag_uses_langchain_models_without_changing_embedding_dimensions():
    from langchain_openai import ChatOpenAI, OpenAIEmbeddings
    service = AIService({'OPENAI_API_KEY': 'test-key'})
    assert isinstance(service.chat_model, ChatOpenAI)
    assert isinstance(service.query_embeddings, OpenAIEmbeddings)
    assert service.query_embeddings.model == service.embedding_model == 'text-embedding-3-small'
    assert service.query_embeddings.dimensions == service.dimensions == 1536
    service.query_embeddings = SimpleNamespace(embed_query=lambda text: [0.1, 0.2])
    assert service.embed_query('수건') == [0.1, 0.2]


def test_summary_model_is_independent_of_embedding_settings():
    from app.summary import summarize_document
    service = AIService({'OPENAI_API_KEY': 'test', 'OPENAI_EMBEDDING_MODEL': 'unsupported'})
    assert 'chat_model' not in service.__dict__ and 'query_embeddings' not in service.__dict__
    service.client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kwargs: SimpleNamespace(
        status='completed', output_text='요약 성공')))
    assert summarize_document(service, '요약할 글')['summary'] == '요약 성공'
    assert 'chat_model' not in service.__dict__ and 'query_embeddings' not in service.__dict__
