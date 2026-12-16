import logging
import os
from pathlib import Path
from functools import cached_property

import tiktoken
from openai import OpenAI, APIConnectionError, APITimeoutError, APIStatusError, AuthenticationError, RateLimitError, LengthFinishReasonError
from requests.exceptions import RequestException
from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from app.config import DEFAULT_EMBEDDING_MODEL, DEFAULT_MODEL, load_settings

logger = logging.getLogger(__name__)
os.environ.setdefault('TIKTOKEN_CACHE_DIR', str(Path(__file__).resolve().parents[1] / '.cache' / 'tiktoken'))


class AIError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


def token_encoding():
    try:
        return tiktoken.get_encoding('cl100k_base')
    except (OSError, RequestException):
        raise AIError('토큰 분할 데이터를 준비하지 못했습니다. 서버 네트워크와 캐시를 확인해 주세요.', 503) from None


class AIService:
    """모델 클라이언트, 공통 호출과 제공자 응답·오류 변환만 담당한다."""

    def __init__(self, settings=None):
        settings = load_settings() if settings is None else settings
        self._api_key = settings.get('OPENAI_API_KEY')
        if not self._api_key:
            raise AIError('서버에 OpenAI API 키가 설정되지 않았습니다.', 503)
        self.model = settings.get('OPENAI_MODEL') or DEFAULT_MODEL
        self.embedding_model = settings.get('OPENAI_EMBEDDING_MODEL') or DEFAULT_EMBEDDING_MODEL
        self.dimensions = 1536

    def _validate_embedding_model(self):
        if self.embedding_model != 'text-embedding-3-small':
            raise AIError('현재 색인은 text-embedding-3-small(1536차원) 설정을 사용합니다.', 503)

    @cached_property
    def client(self):
        return OpenAI(api_key=self._api_key, timeout=25.0, max_retries=0)

    @cached_property
    def chat_model(self):
        return ChatOpenAI(
            model=self.model, api_key=self._api_key, use_responses_api=True,
            reasoning={'effort': 'none'}, timeout=25.0, max_retries=0,
        )

    @cached_property
    def query_embeddings(self):
        self._validate_embedding_model()
        return OpenAIEmbeddings(
            model=self.embedding_model, dimensions=self.dimensions, api_key=self._api_key,
            request_timeout=25.0, max_retries=0, check_embedding_ctx_length=False,
        )

    def call(self, function, **kwargs):
        try:
            return function(**kwargs)
        except AuthenticationError:
            raise AIError('OpenAI 인증에 실패했습니다. 서버의 API 키를 확인해 주세요.', 503) from None
        except RateLimitError:
            raise AIError('OpenAI 요청 한도 또는 크레딧이 부족합니다. 사용량을 확인한 뒤 다시 시도해 주세요.', 429) from None
        except APITimeoutError:
            raise AIError('AI 응답 시간이 초과되었습니다. 잠시 후 다시 시도해 주세요.', 504) from None
        except APIConnectionError:
            raise AIError('OpenAI에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.', 503) from None
        except LengthFinishReasonError:
            raise AIError('AI 답변을 완성하지 못했습니다. 잠시 후 다시 시도해 주세요.') from None
        except APIStatusError as error:
            logger.warning('OpenAI request failed: status=%s', error.status_code)
            raise AIError('AI 요청을 처리하지 못했습니다. 서버의 모델 설정과 접근 권한을 확인해 주세요.') from None

    def embed(self, texts):
        self._validate_embedding_model()
        vectors = []
        for start in range(0, len(texts), 16):
            result = self.call(self.client.embeddings.create, model=self.embedding_model,
                               input=texts[start:start + 16], dimensions=self.dimensions)
            vectors.extend(item.embedding for item in sorted(result.data, key=lambda item: item.index))
        return vectors

    def embed_query(self, question):
        return self.call(self.query_embeddings.embed_query, text=question)

    def generate_text(self, instructions, text, *, max_output_tokens):
        result = self.call(
            self.client.responses.create, model=self.model, reasoning={'effort': 'none'},
            instructions=instructions, input=text, max_output_tokens=max_output_tokens,
        )
        if result.status != 'completed' or not result.output_text.strip():
            raise AIError('AI 응답을 완성하지 못했습니다. 잠시 후 다시 시도해 주세요.')
        return result.output_text.strip()

    def generate_structured(self, prompt, values, schema, *, max_output_tokens):
        chain = prompt | self.chat_model.with_structured_output(
            schema, method='json_schema', strict=True, include_raw=True, max_tokens=max_output_tokens,
        )
        result = self.call(chain.invoke, input=values)
        raw = result.get('raw')
        if raw is None or raw.response_metadata.get('status') != 'completed':
            raise AIError('AI 답변을 완성하지 못했습니다. 잠시 후 다시 시도해 주세요.')
        if result.get('parsing_error') or not isinstance(result.get('parsed'), dict):
            raise AIError('AI 답변을 읽지 못했습니다. 다시 시도해 주세요.')
        return result['parsed']
