import asyncio
import logging
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import (
    BaseModel,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app import agent, db, rag

STATIC_DIR = Path(__file__).resolve().parent / "static"

# app.* 모듈의 로그(검색 Score, LLM 출력 오류 등)를 서버 콘솔에 보이게 한다.
# uvicorn은 자기 로거만 설정하므로 따로 켜지 않으면 INFO 로그가 보이지 않는다.
logging.basicConfig(
    level=logging.INFO, format="%(levelname)s:     %(name)s - %(message)s"
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 서버 시작 시 테이블만 만든다(IF NOT EXISTS라 반복 실행해도 안전).
    # Seed data는 scripts/seed.py로 따로 넣는다.
    conn = db.connect()
    try:
        db.init_schema(conn)
    finally:
        conn.close()
    yield


app = FastAPI(title="AI 게시판 도우미", lifespan=lifespan)


def get_conn():
    # 요청마다 연결을 열고, 응답이 끝나면 닫는다.
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


Conn = Annotated[sqlite3.Connection, Depends(get_conn)]


def text(max_length: int):
    # 앞뒤 공백을 지운 뒤 길이를 검사한다. 공백만 입력하면 빈 값이 되어 거부된다.
    return Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length),
    ]


class PostCreate(BaseModel):
    title: text(100)
    body: text(5000)
    author: text(30)
    tags: list[str] = []

    @field_validator("tags")
    @classmethod
    def check_tags(cls, tags: list[str]) -> list[str]:
        # 개수와 길이는 정규화한 뒤 기준으로 센다. ("#RAG", "rag"는 1개)
        tags = db.normalize_tags(tags)
        if len(tags) > 5:
            raise ValueError("태그는 최대 5개까지 입력할 수 있습니다.")
        if any(len(tag) > 20 for tag in tags):
            raise ValueError("태그는 20자 이하로 입력해 주세요.")
        return tags


class CommentCreate(BaseModel):
    author: text(30)
    body: text(1000)


class Question(BaseModel):
    question: text(500)


class Draft(BaseModel):
    # 저장 전 초안이라 제목은 비워도 된다. 길이 기준은 MCP Tool의 Draft와 같다(PRD §9.6).
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""
    body: text(5000)


class AgentRequest(BaseModel):
    type: Literal["duplicate_check", "writing_help", "summarize"] | None = None
    draft: Draft | None = None
    post_id: Annotated[int, Field(ge=1)] | None = None
    message: text(500) | None = None

    @model_validator(mode="after")
    def check_fields(self):
        # 화면 버튼은 type과 그 유형에 필요한 값 하나만, 자유 입력은 message만 보낸다.
        given = {
            name
            for name in ("draft", "post_id", "message")
            if getattr(self, name) is not None
        }
        if self.type is None:
            if given != {"message"}:
                raise ValueError("type이 없으면 message만 보내야 합니다.")
        else:
            needed = "post_id" if self.type == "summarize" else "draft"
            if given != {needed}:
                raise ValueError(f"{self.type} 요청에는 {needed}만 보내야 합니다.")
        return self


@app.get("/api/posts")
def list_posts(conn: Conn, tag: str | None = None):
    return db.list_posts(conn, tag)


@app.get("/api/posts/{post_id}")
def get_post(post_id: int, conn: Conn):
    post = db.get_post(conn, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="게시글을 찾을 수 없습니다.")
    return post


@app.post("/api/posts", status_code=201)
def create_post(data: PostCreate, conn: Conn):
    post_id = db.create_post(conn, data.title, data.body, data.author, data.tags)
    return db.get_post(conn, post_id)


@app.post("/api/posts/{post_id}/comments", status_code=201)
def create_comment(post_id: int, data: CommentCreate, conn: Conn):
    if db.get_post(conn, post_id) is None:
        raise HTTPException(status_code=404, detail="게시글을 찾을 수 없습니다.")
    return db.create_comment(conn, post_id, data.author, data.body)


@app.post("/api/rag/ask")
def rag_ask(data: Question, conn: Conn):
    # 근거 부족은 200 정상 응답이다. 아래 세 가지는 근거 부족과 구분되는 실패다.
    try:
        return rag.answer(conn, data.question)
    except rag.IndexNotReadyError as error:
        logger.warning("RAG Index 문제: %s", error)
        raise HTTPException(
            status_code=503,
            detail=f"{error} python -m scripts.build_index로 Index를 다시 만들어 주세요.",
        ) from error
    except rag.LLMCallError as error:
        # exception()은 메시지와 함께 원인 예외의 traceback까지 남긴다.
        logger.exception("Gemini 호출 실패")
        raise HTTPException(
            status_code=502, detail="AI 서비스 호출에 실패했습니다."
        ) from error
    except rag.LLMOutputError as error:
        logger.warning("LLM 출력 오류: %s", error)
        raise HTTPException(
            status_code=502, detail="AI 응답을 처리하지 못했습니다."
        ) from error


@app.post("/api/agent/run")
def agent_run(data: AgentRequest, conn: Conn):
    # Tool 실패, AI 호출 실패처럼 처리한 실패는 agent가 200과 status로 돌려준다(ADR-0004).
    # 동기 def Route는 Event Loop가 없는 Worker Thread에서 실행되므로 asyncio.run()을 쓸 수 있다.
    # 실행이 끝날 때까지 이 Worker Thread를 점유한다.
    try:
        return asyncio.run(
            agent.run(
                conn,
                request_type=data.type,
                draft=data.draft.model_dump() if data.draft else None,
                post_id=data.post_id,
                message=data.message,
            )
        )
    except Exception as error:
        # 예상하지 못한 오류. 원인은 agent가 로그에 남겼고, 사용자에게는 정제한 문구만 보낸다.
        raise HTTPException(
            status_code=500, detail="처리 중 오류가 발생했습니다."
        ) from error


# API 라우트를 먼저 등록한 뒤 마지막에 정적 파일을 연결한다.
# 순서가 바뀌면 /api/... 요청도 정적 파일 쪽에서 찾게 된다.
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
