"""LLM과 임베딩 호출 래퍼.

RAG, MCP tool, Agent가 모두 이 두 함수만 쓰게 하면, 나중에 모델이나 제공사를
바꿀 때 이 파일 하나만 고치면 된다.
"""
import os

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()      # .env 파일을 환경변수로 읽기
client = OpenAI()  # OPENAI_API_KEY 환경변수를 자동으로 사용
CHAT_MODEL = os.environ.get("CHAT_MODEL", "gpt-6-luna")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "text-embedding-3-small")


def chat(messages, tools=None, json_mode=False):
    """메시지 배열을 보내고 응답 메시지 하나를 돌려준다.

    반환값의 .content 에 답변 텍스트가, .tool_calls 에 tool 호출 요청이 들어 있다.
    """
    # gpt-6-luna는 Chat Completions에서 reasoning_effort="none"일 때만 tool calling을 지원한다
    kwargs = {"model": CHAT_MODEL, "messages": messages, "reasoning_effort": "none"}
    if tools:
        kwargs["tools"] = tools
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    return client.chat.completions.create(**kwargs).choices[0].message


def embed(texts):
    """문자열 리스트를 임베딩 벡터 리스트로 바꾼다."""
    resp = client.embeddings.create(model=EMBED_MODEL, input=texts)
    return [d.embedding for d in resp.data]
