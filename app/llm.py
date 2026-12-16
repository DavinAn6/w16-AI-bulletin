"""Gemini API 호출.

FastAPI에 의존하지 않는다. 웹 API, RAG, Agent가 같은 함수를 쓰기 때문이다.
"""

import os
from functools import cache

import numpy as np
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel

# .env를 읽어 환경 변수로 등록한다.
# override=True: 같은 이름의 Windows 환경 변수가 있어도 .env 값을 쓴다.
load_dotenv(override=True)

EMBED_DIM = 768


def env(name: str) -> str:
    """필수 환경 변수를 읽는다. 비어 있으면 어떤 값을 채워야 하는지 알려 준다."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f".env의 {name}가 비어 있습니다. .env.example을 참고하세요.")
    return value


@cache
def get_client() -> genai.Client:
    # Key를 직접 넘긴다. 넘기지 않으면 SDK가 GOOGLE_API_KEY를 먼저 찾아 쓸 수 있다.
    # @cache: Client를 처음 한 번만 만들고 이후에는 같은 것을 돌려준다.
    return genai.Client(
        api_key=env("GEMINI_API_KEY"),
        # SDK 재시도는 기본으로 꺼져 있다. 429·5xx·네트워크 오류에 대해
        # 최초 1회 + 재시도 3회까지, 약 1→2→4초 간격으로 다시 시도하도록 켠다.
        http_options=types.HttpOptions(
            retry_options=types.HttpRetryOptions(attempts=4)
        ),
    )


def generate(
    prompt: str, system: str | None = None, schema: type[BaseModel] | None = None
) -> str | None:
    """질문 하나를 보내고 답변 텍스트를 돌려준다. system은 모델에게 주는 역할·규칙 지시다.

    schema(Pydantic 모델)를 주면 그 형식의 JSON 문자열로 답하게 한다(Structured Output).
    형식 검증은 호출하는 쪽이 한다. SDK의 response.parsed는 검증에 실패해도 예외 없이
    None이 되어 실패 이유를 알 수 없기 때문이다. 응답이 비면 None이 올 수 있다.
    """
    response = get_client().models.generate_content(
        model=env("GEMINI_CHAT_MODEL"),
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json" if schema else None,
            response_schema=schema,
        ),
    )
    return response.text


def generate_with_tools(
    contents: list[types.Content],
    system: str,
    declarations: list[types.FunctionDeclaration],
) -> types.GenerateContentResponse:
    """Tool 선언과 대화 기록(contents)을 보내고 응답 객체를 그대로 돌려준다(Function Calling).

    generate()처럼 텍스트만 돌려주면 모델이 요청한 function_call과, 다음 요청에 그대로
    돌려보내야 하는 원본 Content(thought signature 포함)를 잃는다.
    Tool 실행은 SDK가 아니라 호출하는 쪽(Agent)이 직접 한다.
    """
    return get_client().models.generate_content(
        model=env("GEMINI_CHAT_MODEL"),
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=system,
            tools=[types.Tool(function_declarations=declarations)],
        ),
    )


def embed(texts: list[str], task_type: str) -> np.ndarray:
    """텍스트 목록을 Embedding으로 바꿔 (len(texts), 768) 행렬로 돌려준다. 각 행은 길이 1이다.

    task_type은 Chunk를 저장할 때 "RETRIEVAL_DOCUMENT", 질문을 검색할 때 "RETRIEVAL_QUERY".
    gemini-embedding-001은 목록을 넘기면 문자열마다 Embedding을 하나씩 돌려준다.
    """
    response = get_client().models.embed_content(
        model=env("GEMINI_EMBED_MODEL"),
        contents=texts,
        config=types.EmbedContentConfig(
            task_type=task_type, output_dimensionality=EMBED_DIM
        ),
    )
    vectors = np.array([e.values for e in response.embeddings], dtype=np.float32)

    if vectors.shape != (len(texts), EMBED_DIM):
        raise ValueError(f"Embedding 형태가 다릅니다: {vectors.shape}")
    if not np.isfinite(vectors).all():
        raise ValueError("Embedding에 NaN 또는 Infinity가 있습니다.")
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    if (norms == 0).any():
        raise ValueError("길이가 0인 Embedding이 있습니다.")

    # 3072보다 작은 차원으로 줄인 001 Embedding은 길이가 1이 아니라서 직접 정규화한다.
    # 길이가 1이면 Day 3에서 cosine similarity를 내적 한 번으로 계산할 수 있다.
    return vectors / norms
