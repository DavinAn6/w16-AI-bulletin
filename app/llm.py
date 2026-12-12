"""Gemini API 호출.

FastAPI에 의존하지 않는다. 웹 API, RAG, Agent가 같은 함수를 쓰기 때문이다.
"""

import os
from functools import cache

from dotenv import load_dotenv
from google import genai

# .env를 읽어 환경 변수로 등록한다.
# override=True: 같은 이름의 Windows 환경 변수가 있어도 .env 값을 쓴다.
load_dotenv(override=True)


@cache
def get_client() -> genai.Client:
    # Key를 직접 넘긴다. 넘기지 않으면 SDK가 GOOGLE_API_KEY를 먼저 찾아 쓸 수 있다.
    # @cache: Client를 처음 한 번만 만들고 이후에는 같은 것을 돌려준다.
    return genai.Client(api_key=os.environ["GEMINI_API_KEY"])


def generate(prompt: str) -> str:
    """질문 하나를 보내고 답변 텍스트를 돌려준다."""
    response = get_client().models.generate_content(
        model=os.environ["GEMINI_CHAT_MODEL"],
        contents=prompt,
    )
    return response.text
