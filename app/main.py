import logging
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints, field_validator

from app import db, rag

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


# API 라우트를 먼저 등록한 뒤 마지막에 정적 파일을 연결한다.
# 순서가 바뀌면 /api/... 요청도 정적 파일 쪽에서 찾게 된다.
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
