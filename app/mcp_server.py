"""MCP Server. 게시판 기능을 MCP Tool 3개로 노출한다.

실행: python -m app.mcp_server  (stdio. 보통 MCP Client가 자식 프로세스로 띄운다)

Tool은 DB 조회, Embedding 기반 유사 Post 검색, 기존 Tag 집계까지만 한다.
요약·제목·중복 판단 같은 생성과 판단은 Agent가 맡는다. (ADR-0003)

stdout은 MCP 메시지(JSON-RPC)가 오가는 통로다. print()를 쓰면 메시지에 섞이므로
출력은 logging으로 stderr에만 보낸다.
"""

import logging
import sys
import time
from typing import Annotated, TypedDict

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field, StringConstraints

from app import db, rag

logger = logging.getLogger(__name__)

# Embedding 모델 입력 한도는 2,048 Token이다. 한국어는 약 3,500자에서 한도에 닿고
# 넘친 부분은 오류 없이 잘린다. 그래서 검색용 텍스트를 직접 잘라 동작을 드러낸다.
# 측정한 입력 유형은 2,000자에서 모두 한도 안이었지만 보장값은 아니다. (PRD §9.6)
SEARCH_TEXT_MAX_CHARS = 2000

# 아래 값은 Draft 11개로 측정한 경험적 초기값이다. (PRD §9.8)
# rag.MIN_SCORE와 값이 같아도 목적이 달라서 따로 둔다.
DUPLICATE_MIN_SCORE = 0.60  # 이보다 낮은 Post는 무관하다고 보고 후보에서 뺀다
DUPLICATE_MAX_POSTS = 5
TAG_MIN_SCORE = 0.60
TAG_SOURCE_POSTS = 3  # 5개로 늘리면 '회고' 같은 장르 Tag가 더 섞였다
TAG_MAX = 5  # 게시글 Tag 최대 개수와 같다

# Draft 입력 제한. Post 작성 기준(PRD §5.7)을 따르되 저장 전이라 제목은 비워도 된다.
Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=100),
    Field(description="Draft 제목. 없으면 생략한다."),
]
Body = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=5000),
    Field(description="Draft 본문"),
]


# 반환 타입을 TypedDict로 두면 SDK가 Output Schema와 structured_content를 만든다.
# (dict로 두면 structured_content가 비고, list는 {"result": [...]}로 감싸진다.)
class Comment(TypedDict):
    id: int
    author: str
    body: str
    created_at: str


class Post(TypedDict):
    id: int
    title: str
    body: str
    author: str
    created_at: str
    tags: list[str]
    comments: list[Comment]


class Candidate(TypedDict):
    id: int
    title: str
    score: float


class DuplicateResult(TypedDict):
    candidates: list[Candidate]
    search_truncated: bool


class TagSuggestion(TypedDict):
    name: str
    post_ids: list[int]


class TagResult(TypedDict):
    tags: list[TagSuggestion]
    search_truncated: bool


server = MCPServer(
    "bulletin",
    instructions="크래프톤 정글 학습 게시판의 Post를 조회하고, "
    "아직 저장하지 않은 Draft와 비슷한 기존 Post와 Tag를 찾는다.",
)


def search_text(title: str, body: str) -> tuple[str, bool]:
    """Draft를 RAG Document와 같은 형식으로 합치고 앞 SEARCH_TEXT_MAX_CHARS자만 남긴다.

    자르는 것은 검색용 텍스트뿐이다. 원본 Draft는 그대로 Agent가 판단에 쓴다.
    반환: (검색용 텍스트, 잘렸는지)
    """
    lines = ([f"제목: {title}"] if title else []) + ["본문:", body]
    text = "\n".join(lines)
    return text[:SEARCH_TEXT_MAX_CHARS], len(text) > SEARCH_TEXT_MAX_CHARS


def similar_posts(conn, text: str) -> list[tuple[int, str, float]]:
    """전체 Chunk를 검색해 Post별 최고 Score로 묶는다. 반환: [(post_id, title, score)], Score 내림차순.

    rag.search()가 이미 Score 내림차순이라 Post마다 처음 만난 Chunk가 곧 최고 Score다.
    같은 Post의 Chunk가 여러 개 검색돼도 Post는 한 번만 남는다.
    """
    try:
        chunks = rag.search(conn, text, k=None)
    except rag.IndexNotReadyError as error:
        raise ToolError(
            f"{error} python -m scripts.build_index로 Index를 다시 만들어 주세요."
        ) from error
    except rag.LLMCallError as error:
        # ToolError는 traceback을 남기지 않으므로 원인을 여기서 기록한다.
        logger.exception("Gemini Embedding 호출 실패")
        raise ToolError("AI 서비스 호출에 실패했습니다.") from error

    best: dict[int, tuple[str, float]] = {}
    for chunk in chunks:
        best.setdefault(chunk["post_id"], (chunk["title"], chunk["score"]))
    return [(post_id, title, score) for post_id, (title, score) in best.items()]


def elapsed_ms(start: float) -> int:
    return round((time.perf_counter() - start) * 1000)


@server.tool()
def get_post(
    post_id: Annotated[int, Field(ge=1, description="조회할 Post ID")],
) -> Post:
    """Post ID로 원본 Post의 제목, 본문, 작성자, Tag, Comment를 조회한다.

    DB를 직접 읽으므로 최근에 달린 Comment도 보인다. 없는 ID면 오류를 반환한다.
    """
    start = time.perf_counter()
    conn = db.connect()
    try:
        post = db.get_post(conn, post_id)
    finally:
        conn.close()
    if post is None:
        raise ToolError(f"#{post_id} 게시글을 찾을 수 없습니다.")
    logger.info(
        "tool=get_post post_id=%d comments=%d outcome=ok %dms",
        post_id,
        len(post["comments"]),
        elapsed_ms(start),
    )
    return post


@server.tool()
def detect_duplicate(body: Body, title: Title = "") -> DuplicateResult:
    """Draft와 의미가 가까운 기존 Post(Similar Post)를 최대 5개 찾는다.

    score는 의미 유사도(cosine similarity)이며 중복 확률이 아니다. 중복 여부는
    get_post로 원문과 Comment를 확인해서 판단해야 한다. 빈 목록은 기준을 넘는 후보가
    없다는 뜻이지 중복 게시글이 없다는 보장이 아니다. search_truncated가 true면
    Draft 앞 2,000자만 검색에 쓰였다.
    """
    start = time.perf_counter()
    text, truncated = search_text(title, body)
    conn = db.connect()
    try:
        posts = similar_posts(conn, text)
    finally:
        conn.close()

    # Threshold와 개수 제한은 원래 Score로 하고, 반올림은 응답을 만들 때만 한다.
    # 먼저 반올림하면 0.5998이 0.600이 되어 기준을 통과해 버린다.
    kept = [p for p in posts if p[2] >= DUPLICATE_MIN_SCORE][:DUPLICATE_MAX_POSTS]
    candidates = [
        Candidate(id=post_id, title=title_, score=round(score, 3))
        for post_id, title_, score in kept
    ]
    logger.info(
        "tool=detect_duplicate title_chars=%d body_chars=%d search_truncated=%s "
        "results=%d outcome=ok %dms",
        len(title),
        len(body),
        truncated,
        len(candidates),
        elapsed_ms(start),
    )
    return DuplicateResult(candidates=candidates, search_truncated=truncated)


@server.tool()
def suggest_tags(body: Body, title: Title = "") -> TagResult:
    """Draft와 비슷한 기존 Post 최대 3개의 Tag를 모아 최대 5개 추천한다.

    게시판에 이미 있는 Tag만 추천하며 새 Tag는 만들지 않는다. post_ids는 그 Tag를 가진
    유사 Post다. '회고'처럼 글의 종류를 나타내는 Tag가 섞일 수 있으니 Draft에 맞는지
    확인해서 고른다. search_truncated가 true면 Draft 앞 2,000자만 검색에 쓰였다.
    """
    start = time.perf_counter()
    text, truncated = search_text(title, body)
    conn = db.connect()
    try:
        posts = similar_posts(conn, text)
        tags_of = {post["id"]: post["tags"] for post in db.list_posts(conn)}
    finally:
        conn.close()

    sources = [p for p in posts if p[2] >= TAG_MIN_SCORE][:TAG_SOURCE_POSTS]
    # Tag마다 그 Tag를 가진 Post의 Score를 더한다. Post가 Score 내림차순이고 Tag는 저장 순서라
    # dict에 처음 들어간 순서가 곧 "처음 나온 순서"다. sorted()는 안정 정렬이라 동점이면 그 순서를 지킨다.
    totals: dict[str, float] = {}
    post_ids: dict[str, list[int]] = {}
    for post_id, _, score in sources:
        for name in tags_of.get(post_id, []):
            totals[name] = totals.get(name, 0.0) + score
            post_ids.setdefault(name, []).append(post_id)
    ranked = sorted(totals, key=lambda name: -totals[name])[:TAG_MAX]
    tags = [TagSuggestion(name=name, post_ids=post_ids[name]) for name in ranked]

    logger.info(
        "tool=suggest_tags title_chars=%d body_chars=%d search_truncated=%s "
        "source_posts=%d results=%d outcome=ok %dms",
        len(title),
        len(body),
        truncated,
        len(sources),
        len(tags),
        elapsed_ms(start),
    )
    return TagResult(tags=tags, search_truncated=truncated)


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        stream=sys.stderr,
        format="%(levelname)s:     %(name)s - %(message)s",
    )
    # FastAPI Lifespan을 거치지 않는 별도 프로세스라서 테이블을 여기서 준비한다.
    # IF NOT EXISTS라 반복해도 안전하다. Seed는 넣지 않는다.
    conn = db.connect()
    try:
        db.init_schema(conn)
    finally:
        conn.close()
    server.run(transport="stdio")
