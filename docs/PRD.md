# AI 게시판 도우미 PRD

크래프톤 정글 Week 16 · 게시판 기능, RAG·MCP·Agent 명세, 검증 기준과 실행 기록.

관련 문서 · [README](../README.md) · [용어집](../GLOSSARY.md) · [설계 결정 기록](./adr/)

## 구현 현황

| 단계 | 구현 내용 |
|---|---|
| Day 1 | 게시글 목록·상세·작성, 댓글 작성, 태그 필터 |
| Day 2 | Gemini API 연결, RAG 인덱스 생성 |
| Day 3 | 게시판 검색과 근거 기반 답변, AI 도우미 화면 |
| Day 4 | MCP 서버와 도구 3개 |
| Day 5 | Agent의 네 요청 유형, 화면 연결과 통합 시나리오 검증 |

## 목차

1. [프로젝트 범위](#1-프로젝트-범위)
2. [사용 기술](#2-사용-기술)
3. [시스템 구조](#3-시스템-구조)
4. [데이터 구조](#4-데이터-구조)
5. [API 명세](#5-api-명세)
6. [웹 화면](#6-웹-화면)
7. [기본 데이터](#7-기본-데이터)
8. [RAG 명세](#8-rag-명세)
9. [MCP 명세](#9-mcp-명세)
10. [Agent 명세](#10-agent-명세)
11. [검증과 완료 기준](#11-검증과-완료-기준)
12. [설계 결정 기록](#12-설계-결정-기록)

## 1. 프로젝트 범위

### 1.1 목표

크래프톤 정글 학습 게시판을 만들고, 글과 댓글을 활용해 질문 답변·요약·글쓰기 점검을 제공함.

게시판은 AI 도우미가 쓸 데이터를 저장하는 데 필요한 기능으로 범위를 잡음. 과제의 목표는 검색·도구 호출·요청 처리 흐름을 직접 구현하는 것임.

| 기술 | 구현 목표 |
|---|---|
| RAG | 관련 게시글을 검색하고 이를 근거로 답변 생성 |
| MCP | 게시판 기능을 AI가 호출할 수 있는 도구로 제공 |
| Agent | 사용자 요청에 따라 필요한 도구를 판단하고 실행 |

### 1.2 기능 범위

| 기능 | 세부 기능 |
|---|---|
| 게시판 | 게시글 목록, 상세 조회, 작성, 댓글 작성, 태그 필터 |
| AI 질의응답 | 게시판 데이터 기반 답변 및 출처 제공 |
| AI 요약 | 게시글 본문 및 댓글 요약 |
| AI 글쓰기 보조 | 중복 확인, 제목 추천, 태그 추천 |
| MCP | 게시판 기능을 도구로 제공 |
| Agent | 요청 분석, 도구 선택 및 실행, 최종 응답 생성 |

### 1.3 제외 범위

| 기능 | 제외 이유 |
|---|---|
| 게시글·댓글 수정 및 삭제 | RAG 인덱스 동기화 복잡도 감소 |
| 회원가입 및 로그인 | 작성자는 닉네임 문자열로 저장 |
| 페이지 나누기 | 수십 개 규모의 게시글을 한 목록으로 조회 |
| 키워드 검색 화면 | 통합 시나리오에 필요하지 않아 `search_posts` 도구와 함께 제외 (§9.3) |
| 생성형 MCP 도구 (`summarize_thread`, `create_post_draft`) | 요약과 제목 생성은 Agent가 담당. [ADR-0003](./adr/0003-mcp-tools-delegate-generation-to-agent.md) |
| 운영자 보조, 주간 리포트 | 해당 기능의 집계 도구는 범위에서 제외. 과제 요구는 최소 네 가지 요청 유형 (§10.3) |
| Agent의 게시글·댓글 자동 저장 | Agent는 제안을 반환하며 실제 저장은 사용자가 저장 버튼으로 실행 |
| ORM 및 별도 서비스 계층 | 현재 데이터 접근 범위는 `db.py`의 SQL 함수로 처리 |

## 2. 사용 기술

### 2.1 애플리케이션

| 영역 | 기술 |
|---|---|
| 언어 | Python 3.14 |
| 서버 | FastAPI |
| 웹 화면 | HTML, CSS, JavaScript, Fetch |
| 데이터베이스 | SQLite (`sqlite3`) |
| LLM | Gemini API (`google-genai`) |
| 임베딩 | Gemini API (`google-genai`) |
| 벡터 검색 | NumPy |
| MCP | MCP Python SDK v2 (`mcp==2.3.0`), stdio |
| Agent | Python 직접 구현, Gemini Native Function Calling (수동 실행) |

### 2.2 개발 도구

| 영역 | 기술 |
|---|---|
| 패키지 관리 | venv, pip, requirements.txt |
| 환경 변수 | python-dotenv |
| Testing | pytest, FastAPI TestClient |
| HTTP 테스트 클라이언트 | httpx2 |
| 코드·형식 검사 | Ruff |
| CI | GitHub Actions 미구성 |

### 2.3 구현 원칙

- 서버는 동기 `def` 라우트를 기본으로 사용함. MCP 클라이언트는 비동기 API를 사용하며, 동기 Agent 라우트 안에서 `asyncio.run()`으로 실행함.
- DB 조회와 저장은 `sqlite3`로 SQL을 직접 실행함.
- 웹 화면은 별도 프레임워크 없이 화면별 HTML·JavaScript 파일로 구성함.
- 벡터 유사도와 상위 후보 검색은 NumPy로 구현함.
- Agent의 분류·도구 선택·호출 제어는 Python으로 구현함. 별도 Agent 프레임워크 미사용.

### 2.4 개발 환경과 패키지

- 개발 환경은 Python 3.14.10과 Windows.
- 사용하는 패키지의 버전은 `requirements.txt`에서 `==`로 고정함.
- FastAPI TestClient의 HTTP 클라이언트는 `httpx2`를 사용함.
- MCP 서버는 SDK v2의 `MCPServer`를 사용함. `mcp==2.3.0`과 기존 패키지를 설치한 환경에서 `pip check`로 충돌이 없음을 확인함.

## 3. 시스템 구조

### 3.1 전체 구조

게시판 조회·저장과 검색 인덱스 생성 경로.

```mermaid
flowchart LR
    Browser["브라우저<br/>목록 · 상세 · 작성"] <-->|HTTP 요청 / JSON 응답| API["FastAPI<br/>app/main.py"]
    API --> DB["app/db.py"]
    Build["scripts/build_index.py"] --> RAG["app/rag.py"]
    RAG -->|게시글 조회 · 청크 교체| DB
    RAG -->|청크 임베딩| LLM["app/llm.py"]
    LLM --> Gemini["Gemini API"]
    DB --> SQLite[("SQLite<br/>posts · comments · post_tags · chunks")]
```

FastAPI는 `db.py`의 `list_posts()`, `get_post()`, `create_post()`, `create_comment()`를 호출함. 인덱스 생성 스크립트는 같은 DB의 글을 읽고 임베딩을 만든 뒤 `replace_chunks()`로 검색 데이터를 교체함. [§8.8](#88-rag-인덱스-생성-및-갱신)

별도 RAG API의 질의응답 경로.

```mermaid
flowchart LR
    Request["RAG API 호출"] -->|POST /api/rag/ask| API["FastAPI<br/>app/main.py"]
    API -->|"rag.answer()"| RAG["app/rag.py<br/>search() · answer()"]
    RAG -->|청크와 제목 조회| DB["app/db.py"]
    RAG -->|질문 Embedding · 답변 생성| LLM["app/llm.py"]
    LLM --> Gemini["Gemini API"]
```

`rag.py`는 예외를 반환 경로 밖으로 전달하고 `main.py`가 HTTP 상태 코드로 변환함. 현재 AI 도우미 화면은 아래 Agent 경로를 사용하며, 질문 유형의 검색·답변에는 같은 `rag.answer()`를 사용함.

MCP 서버는 별도 프로세스에서 `db.py`와 `rag.search()`를 직접 사용함. 예상한 검색 오류는 `mcp_server.py`에서 `ToolError`로 변환함. §9.2에 클라이언트와 서버의 연결 구조를 정리함.

작성·상세·AI 도우미 화면의 Agent 경로.

```mermaid
flowchart LR
    Browser["브라우저<br/>작성 · 상세 · AI 도우미"] -->|POST /api/agent/run| API["FastAPI<br/>app/main.py"]
    API --> Agent["app/agent.py<br/>유형 결정 · 실행 · 검증"]
    Agent -->|분류 · 판단 · 최종 생성| LLM["app/llm.py → Gemini API"]
    Agent -->|question| RAG["rag.answer()"]
    Agent -->|"MCP Client (stdio)"| MCP["MCP Server<br/>app/mcp_server.py"]
    Agent -->|실행 기록| Log[("logs/agent.log")]
```

Agent는 `question`을 `rag.answer()`로 직접 처리함. 요약·글쓰기 보조·중복 점검을 실행할 때는 MCP 서버를 자식 프로세스로 띄워 도구를 호출함.

### 3.2 모듈별 역할

| 모듈 | 책임 |
|---|---|
| `app/main.py` | FastAPI 앱 생성, 라우팅, 요청 검증, 정적 파일 서빙 |
| `app/db.py` | DB 연결, SQL 실행, 데이터 접근, 태그 정규화 |
| `app/schema.sql` | 데이터베이스 스키마 정의 |
| `app/llm.py` | Gemini 클라이언트, 임베딩과 텍스트 생성, 정규화와 구조화 출력, Function Calling 요청 |
| `app/rag.py` | RAG 문서·청크 변환, 인덱스 생성, 청크 검색(`search()`), 답변 생성(`answer()`) |
| `app/mcp_server.py` | MCP 서버, 도구 3개, 입력 검증, 오류 변환과 호출 로그 |
| `app/agent.py` | 유형 결정, 도구 호출, 중복 점검 반복, 결과 검증, 도구 호출 기록과 실행 로그 |
| `app/static/` | 웹 화면 화면 및 API 호출 |
| `scripts/seed.py` | DB 초기화 및 기본 데이터 적재 |
| `scripts/build_index.py` | RAG 인덱스 전체 재생성 |
| `scripts/check_mcp.py` | 실제 stdio로 MCP 서버를 실행해 도구 목록과 호출 확인 |
| `scripts/check_agent.py` | 실제 stdio와 Gemini로 Agent 검증 요청 실행 |
| `scripts/check_llm.py` | Gemini 모델 ID 확인 및 생성 호출 확인 |
| `tests/` | 기능 및 동작 검증 |

### 3.3 데이터 접근

<a href="./assets/data-access.png"><img src="./assets/data-access.png" alt="웹 API, RAG, MCP 서버, 기본 데이터 적재 스크립트가 app/db.py를 통해 SQLite에 접근" width="560"></a>

웹 API, RAG 인덱스 생성, 기본 데이터 적재, MCP 서버는 모두 `db.py`의 SQL 함수를 사용함. MCP 서버는 별도 프로세스에서 stdio로 연결되며 자체 SQLite 연결을 열어 조회함. (§9)

### 3.4 게시글 저장 요청

새 게시글을 저장할 때 브라우저에서 DB까지 이어지는 경로.

<a href="./assets/post-request.png"><img src="./assets/post-request.png" alt="브라우저의 저장 요청부터 FastAPI 입력 검증, 게시글·태그 저장, HTTP 201 응답, 상세 화면 이동까지의 흐름" width="560"></a>

### 3.5 DB 연결

| 항목 | 정책 |
|---|---|
| 연결 수명 | 요청마다 생성하고 응답 처리 후 종료 |
| 연결 공유 | 요청 간 공유하지 않음 |
| 스레드 검사 | `check_same_thread=False` |
| 행 반환 형식 | `sqlite3.Row` |
| 외래 키 | 연결마다 `PRAGMA foreign_keys = ON` |
| SQL 인자 | `?` 자리표시자와 튜플 사용 |
| DB 파일 경로 | `db.py`의 `DB_PATH` |
| 스키마 초기화 | FastAPI Lifespan |
| 트랜잭션 | 게시글과 태그 저장, RAG 인덱스 교체를 각각 하나의 트랜잭션으로 처리 |

FastAPI의 동기 의존성과 라우트가 서로 다른 스레드에서 실행될 수 있어 `check_same_thread=False`를 사용함.

스키마는 `CREATE TABLE IF NOT EXISTS`로 정의해 서버 시작 시 반복해서 실행할 수 있음.

### 3.6 폴더 구조

```text
w16-AI-bulletin/
├── app/
│   ├── __init__.py
│   ├── main.py          FastAPI와 게시판 API
│   ├── db.py            SQLite 연결과 데이터 접근
│   ├── llm.py           Gemini API 호출과 Embedding 검증·정규화
│   ├── rag.py           RAG 문서 변환, 청크 분할, 인덱스 생성과 검색
│   ├── mcp_server.py    MCP Server와 Tool
│   ├── agent.py         Agent
│   ├── schema.sql       게시판 및 RAG Index 테이블
│   └── static/
│       ├── index.html / index.js  목록
│       ├── post.html / post.js    상세
│       ├── new.html / new.js      작성
│       ├── assistant.html / assistant.js  AI 도우미
│       ├── agent.js              Agent 호출과 결과 표시 (작성·상세·AI 도우미 공통)
│       ├── common.js             공통 API 호출
│       └── style.css             공통 스타일
├── scripts/
│   ├── seed.py          기본 데이터 적재
│   ├── check_llm.py     Gemini 모델 확인과 생성 테스트
│   ├── check_mcp.py     MCP stdio 호출 확인
│   ├── check_agent.py   Agent 실제 실행 확인
│   └── build_index.py   RAG Index 전체 재생성
├── data/
│   ├── seed_posts.json  기본 데이터 원본
│   └── bulletin.db      실행 시 생성
├── tests/
│   ├── conftest.py      게시판 API 테스트 설정
│   ├── test_api.py      게시판 API 테스트
│   ├── test_rag.py      RAG Index 테스트
│   ├── test_rag_ask.py  RAG 질의응답 테스트
│   ├── test_mcp.py      MCP Tool 테스트
│   └── test_agent.py    Agent 테스트
├── logs/
│   └── agent.log        Agent 실행 로그 (실행 시 생성)
├── docs/
│   ├── PRD.md
│   ├── adr/             설계 결정 기록
│   └── assets/          문서 이미지
├── .env.example
├── .gitignore
├── GLOSSARY.md
├── README.md
├── requirements.txt
└── pyproject.toml
```

`bulletin.db`와 `logs/`는 실행 시 생성하며 Git에서 제외함.

## 4. 데이터 구조

### 4.1 테이블 관계

```mermaid
erDiagram
    posts ||..o{ comments : "post_id"
    posts ||--o{ post_tags : "post_id"
    posts ||..o{ chunks : "post_id"
    posts {
        integer id PK
        text title
        text body
        text author
        text created_at
    }
    comments {
        integer id PK
        integer post_id FK
        text author
        text body
        text created_at
    }
    post_tags {
        integer post_id PK, FK
        text name PK
    }
    chunks {
        integer id PK
        integer post_id FK
        integer chunk_index
        text text
        blob embedding
        text embed_model
        integer dim
    }
```

PK는 테이블 안의 행을 식별하는 기본 키, FK는 다른 테이블의 행을 가리키는 외래 키. 댓글·태그·청크의 `post_id`는 `posts.id`를 참조함.

### 4.2 테이블 정의

#### posts

| 필드 | 자료형 | 제약 |
|---|---|---|
| id | INTEGER | PK, AUTOINCREMENT |
| title | TEXT | NOT NULL |
| body | TEXT | NOT NULL |
| author | TEXT | NOT NULL |
| created_at | TEXT | NOT NULL |

#### comments

| 필드 | 자료형 | 제약 |
|---|---|---|
| id | INTEGER | PK, AUTOINCREMENT |
| post_id | INTEGER | FK → posts.id, NOT NULL |
| author | TEXT | NOT NULL |
| body | TEXT | NOT NULL |
| created_at | TEXT | NOT NULL |

#### post_tags

| 필드 | 자료형 | 제약 |
|---|---|---|
| post_id | INTEGER | FK → posts.id, NOT NULL |
| name | TEXT | NOT NULL |

복합 기본 키는 `(post_id, name)`.

#### chunks

`chunks`에 검색용 청크 텍스트와 임베딩을 저장함. 게시글 하나에 청크 여러 개를 연결할 수 있음.

| 필드 | 자료형 | 제약 |
|---|---|---|
| id | INTEGER | PK, AUTOINCREMENT |
| post_id | INTEGER | FK → posts.id, NOT NULL |
| chunk_index | INTEGER | NOT NULL, 0부터 시작 |
| text | TEXT | NOT NULL |
| embedding | BLOB | NOT NULL, 정규화한 float32 벡터 |
| embed_model | TEXT | NOT NULL |
| dim | INTEGER | NOT NULL |

고유 제약은 `(post_id, chunk_index)`.

[실제 SQL 정의](../app/schema.sql)

### 4.3 저장 규칙

| 항목 | 규칙 |
|---|---|
| 게시글 / 댓글 | 추가만 허용. 수정 및 삭제 불가 |
| ID | 데이터베이스에서 자동 부여하는 정수 |
| 작성자 | 게시글·댓글에 입력된 닉네임 문자열 |
| 태그 | 소문자 문자열로 저장 |
| created_at | ISO 8601, 초 단위, 서버 로컬 시간, 시간대 표기 없음 |
| 참조 무결성 | 존재하는 게시글에만 댓글, 태그, 청크 연결 가능 |

`created_at`은 서버에서 저장 시점에 결정함. 기본 데이터는 원본 JSON에 기록된 날짜를 사용함.

### 4.4 태그 정규화

`db.normalize_tags()`에서 다음 규칙을 순서대로 적용함.

1. 앞뒤 공백 제거
2. 앞의 `#` 제거 (연속된 `#` 포함)
3. 남은 앞뒤 공백 제거
4. 소문자 변환
5. 빈 값 제거
6. 중복 제거 및 입력 순서 유지

```python
# Input
["#RAG", " rag ", "Embedding", ""]

# Output
["rag", "embedding"]
```

웹 API, 적재 스크립트, MCP 도구, Agent에서 동일한 규칙을 적용함.

## 5. API 명세

### 5.1 경로 목록

| 메서드 | 경로 | 역할 | 성공 |
|---|---|---|---|
| GET | `/api/posts` | 게시글 목록 조회 | 200 |
| GET | `/api/posts/{post_id}` | 게시글 상세 조회 | 200 |
| POST | `/api/posts` | 게시글 작성 | 201 |
| POST | `/api/posts/{post_id}/comments` | 댓글 작성 | 201 |
| POST | `/api/rag/ask` | RAG 질의응답 | 200 |
| POST | `/api/agent/run` | Agent 실행 | 200 |

`/api/rag/ask` 입출력은 §5.6, Agent의 요청 유형별 입출력은 §10.10에 정의함.

### 5.2 GET /api/posts

게시글을 최신순으로 조회함.

**쿼리 인자**

| 인자 | 필수 | 역할 |
|---|---|---|
| `tag` | 선택 | 태그를 정규화한 뒤 해당 태그가 붙은 게시글만 조회 |

**응답**

```json
[
  {
    "id": 36,
    "title": "RAG에서 chunk size는 어떻게 정하나요?",
    "author": "용맹한 족제비",
    "tags": ["rag", "embedding"],
    "created_at": "2026-12-11T09:30:00",
    "comment_count": 2
  }
]
```

**규칙**

- `created_at DESC`, `id DESC` 순으로 정렬함.
- 목록에는 본문과 댓글 내용을 포함하지 않음.
- 태그 필터에 동일한 태그 정규화를 적용함.
- 정규화한 태그가 빈 값이면 전체 목록을 반환함.
- 해당 태그의 게시글이 없으면 빈 배열을 반환함.

### 5.3 GET /api/posts/{post_id}

게시글 본문, 태그, 댓글을 포함한 상세 정보를 조회함.

**응답**

```json
{
  "id": 36,
  "title": "RAG에서 chunk size는 어떻게 정하나요?",
  "body": "문서를 나눌 때 chunk size와 overlap 기준이 궁금합니다.",
  "author": "용맹한 족제비",
  "tags": ["rag", "embedding"],
  "created_at": "2026-12-11T09:30:00",
  "comments": [
    {
      "id": 80,
      "author": "졸린 수달",
      "body": "overlap을 조금 두면 맥락 보존에 도움이 됩니다.",
      "created_at": "2026-12-11T10:00:00"
    }
  ]
}
```

**규칙**

- 댓글은 `created_at ASC`, `id ASC` 순으로 정렬함.
- 해당 게시글이 없으면 404를 반환함.

### 5.4 POST /api/posts

새 게시글을 저장함.

**요청**

```json
{
  "title": "제목",
  "body": "본문",
  "author": "작성자",
  "tags": ["rag", "embedding"]
}
```

**응답**

`GET /api/posts/{post_id}`와 같은 형식으로 반환함. 새 게시글의 `comments`는 빈 배열.

**규칙**

- 게시글과 태그를 하나의 트랜잭션으로 저장함.
- ID와 작성일은 서버에서 결정함.
- 요청에 `id` 또는 `created_at`이 포함되어도 무시함.

### 5.5 POST /api/posts/{post_id}/comments

특정 게시글에 댓글을 추가함.

**요청**

```json
{
  "author": "작성자",
  "body": "댓글 내용"
}
```

**응답**

```json
{
  "id": 80,
  "author": "작성자",
  "body": "댓글 내용",
  "created_at": "2026-12-11T10:00:00"
}
```

존재하지 않는 게시글 ID에 댓글을 작성하면 404를 반환함.

### 5.6 POST /api/rag/ask

게시판 데이터를 근거로 질문에 답하고 참고 게시글을 반환함. 검색, 출처 검증, 오류 처리 규칙은 [§8.9](#89-청크-검색)~[§8.11](#811-근거-부족-및-오류-처리)에 정의함.

**요청**

```json
{
  "question": "문맥 교환 비용이 왜 스레드가 더 싼가요?"
}
```

**응답**

```json
{
  "answer": "같은 프로세스의 스레드는 주소 공간을 공유해서 ...",
  "insufficient_evidence": false,
  "sources": [
    {"id": 34, "title": "문맥 교환(context switch) 때 실제로 저장되는 것들"},
    {"id": 3, "title": "프로세스와 스레드의 차이를 한 문장으로 정리하면?"}
  ]
}
```

| 필드 | 의미 |
|---|---|
| `answer` | 답변 본문 |
| `insufficient_evidence` | 근거 부족 여부. 부분 근거도 `true` |
| `sources` | 답변에 사용한 게시글 ID와 DB에 저장된 제목 |

| 응답 유형 | `insufficient_evidence` | `sources` |
|---|---|---|
| 충분한 근거 | `false` | 1개 이상 |
| 부분 근거 | `true` | 1개 이상 |
| 근거 부족 | `true` | 빈 배열 |

**규칙**

- 근거 부족은 정상 응답으로 처리해 HTTP 200을 반환함.
- 검색 점수와 청크 순번은 검색 로그에 남김. 답변 API는 답변 본문과 참고 게시글을 반환함.

### 5.7 입력 검증

| 필드 | 검증 |
|---|---|
| 게시글 title | 1~100자 |
| 게시글 body | 1~5,000자 |
| 댓글 body | 1~1,000자 |
| author | 1~30자 |
| tags | 정규화 후 0~5개 |
| 태그 name | 1~20자 |
| RAG question | 1~500자 |

- 문자열의 앞뒤 공백을 제거한 후 검증함.
- 공백만 있는 문자열은 거부함.
- `tags`는 생략 가능하며 기본값은 빈 배열임.
- 태그의 개수와 길이는 정규화 이후에 검사함.

### 5.8 오류 응답

FastAPI 기본 오류 응답 형식을 사용함.

| 상황 | 상태 코드 |
|---|---|
| 존재하지 않는 게시글 조회 | 404 |
| 존재하지 않는 게시글에 댓글 작성 | 404 |
| 입력값 검증 실패 | 422 |
| 숫자가 아닌 게시글 ID | 422 |
| RAG 인덱스가 비었거나 저장된 모델·차원이 현재 설정과 다름 | 503 |
| Gemini API 호출 최종 실패 (SDK 재시도 이후) | 502 |
| LLM 출력 오류 ([§8.11](#811-근거-부족-및-오류-처리)) | 502 |

RAG 오류의 `detail`은 문자열임. 원인별 메시지는 §8.11을 따름.

404 응답 예시

```json
{
  "detail": "게시글을 찾을 수 없습니다."
}
```

422는 FastAPI가 생성하는 `detail` 배열을 사용함. 각 항목에는 `loc`, `msg` 등이 포함됨.

게시판·RAG API는 FastAPI 기본 오류 응답을 사용함. MCP 오류는 §9.10, Agent가 처리한 실패는 §10.9에 정의함. [ADR-0004](./adr/0004-agent-returns-failures-as-run-records.md)

## 6. 웹 화면

### 6.1 화면 목록

| 화면 | 파일 | 동작 |
|---|---|---|
| 목록 | `index.html`, `index.js` | 최신 게시글과 댓글 수 표시, 태그 필터 |
| 상세 | `post.html`, `post.js` | 본문·댓글 조회 및 댓글 작성, AI 요약 |
| 작성 | `new.html`, `new.js` | 게시글 저장, AI 점검과 제안 적용 |
| AI 도우미 | `assistant.html`, `assistant.js` | 자유 입력으로 질문 답변·중복 점검·글쓰기 보조·요약 실행 |

상세·작성·AI 도우미의 결과 처리는 공통 `agent.js`를 사용함. 세 화면은 `/api/agent/run`에 요청을 보내며, `/api/rag/ask`는 별도 API로 유지함.

### 6.2 화면 구성

목록·상세·작성 그림은 게시판 기능 구현 시 촬영한 화면. 이후 상세에 `AI 요약`, 작성에 `AI로 점검`을 추가함.

#### 목록 화면

<a href="./assets/screen-list.png"><img src="./assets/screen-list.png" alt="게시판 목록 화면의 전체 글 수, 글쓰기 버튼, 제목·태그·작성자·작성일·댓글 수" width="480"></a>

- 태그 선택 시 `GET /api/posts?tag=...`로 목록을 다시 조회함.
- 빈 목록 및 API 오류에 대한 안내를 표시함.

#### 상세 화면

<a href="./assets/screen-detail.png"><img src="./assets/screen-detail.png" alt="게시글 상세 화면의 목록 링크, 제목·본문·태그, 댓글 목록과 작성 폼" width="480"></a>

- 댓글이 없으면 빈 목록을 숨김.
- AI 요약 버튼과 결과 표시는 §10.12를 따름.

#### 작성 화면

<a href="./assets/screen-new.png"><img src="./assets/screen-new.png" alt="글쓰기 화면의 작성자·제목·본문·태그 입력란, 저장과 취소 버튼" width="480"></a>

- 태그 입력란은 쉼표로 구분된 값을 받음.
- AI로 점검 버튼, 결과 표시, 제안 적용은 §10.12를 따름.

#### AI 도우미 화면

자유 입력란에 요청을 적고 `보내기`를 누르면 `assistant.js`가 `message`를 `/api/agent/run`에 전달함.

- 모든 화면의 헤더에 `AI 도우미` 링크 표시.
- 요청 중에는 버튼을 비활성화하고 `처리 중…`을 표시함. 종료 후 `보내기`로 복구함.
- 질문 답변이면 답변 본문과 참고 게시글 링크를 표시함. `insufficient_evidence`가 `true`면 답변 위에 근거 부족 안내를 표시함.
- 다른 유형은 중복 판단·제안, 제목·태그, 요약 등 유형별 결과와 도구 호출 기록을 표시함. (§10.12)
- 요청이 실패하면 오류를 표시하며 입력과 이전 결과를 유지함. 답변과 모델이 생성한 제목은 `textContent`로 표시함.

[Day 3 질의응답 전용 화면 구성 예시](./assets/ai-assistant.png)

### 6.3 화면 이동

<a href="./assets/user-flow.png"><img src="./assets/user-flow.png" alt="게시판 목록에서 상세와 글쓰기로 이동하는 경로, 댓글 작성 후 상세 갱신과 새 글 저장 후 상세 이동" width="560"></a>

### 6.4 공통 동작

| 항목 | 구현 규칙 |
|---|---|
| API 호출 | `common.js`의 `api()` 재사용 |
| XSS 방지 | 사용자 입력은 `textContent`로 표시 |
| 줄바꿈 | `white-space: pre-wrap` |
| 작성일 | `YYYY-MM-DD HH:mm` 형식 |
| 댓글 작성 후 | 상세 API 재호출 및 화면 갱신 |
| 중복 저장 방지 | 요청 중 저장 버튼 비활성화 |
| 오류 처리 | 오류 메시지 표시 및 기존 입력 유지 |
| 입력 검증 | HTML `required`, `maxlength` 사용 |

FastAPI 오류 응답의 `detail`이 문자열이면 그대로 표시하고, 배열이면 각 항목의 `loc`과 `msg`를 표시함.

웹 화면과 API는 동일한 서버에서 제공하므로 별도의 CORS 설정은 사용하지 않음.

### 6.5 화면 스타일

| 항목 | 규칙 |
|---|---|
| CSS | 프레임워크 없이 `style.css` 사용 |
| 글꼴 | Pretendard v1.3.9, 시스템 폰트 대체 |
| 배경 | 미색 배경, 흰색 카드 |
| 헤더 | 둥근 형태 |
| 주요 버튼 | 검정색 |
| 개수 표시 | 라임색 |
| 태그 | 문자열별 고정 파스텔 색 6종 |
| 레이아웃 | 모바일 화면 대응 |

색상 및 간격은 CSS 변수로 관리함.

AI 기능에서도 기존 `card`, `button`, `form`, `tag`, `badge` 등의 클래스를 재사용함.

작동하는 버튼만 화면에 배치함.

## 7. 기본 데이터

### 7.1 기본 데이터 구성

| 항목 | 내용 |
|---|---|
| 원본 | `data/seed_posts.json` |
| 게시글 수 | 36개 |
| 댓글 수 | 총 90개, 게시글별 0~5개 |
| 언어 | 한국어 |
| 작성자 | 형용사 + 동물 형태의 닉네임 12개 |
| 작성일 범위 | 2026-11-14 ~ 2026-12-11 |

### 7.2 게시글 주제

| 주제 | 게시글 수 |
|---|---:|
| 정글 학습 Q&A | 9 |
| 알고리즘 스터디 | 9 |
| 운영체제 / 네트워크 | 9 |
| 프로젝트 회고 | 9 |
| 합계 | 36 |

### 7.3 JSON 구조

```json
{
  "title": "제목",
  "body": "본문",
  "author": "용맹한 족제비",
  "tags": ["os", "thread"],
  "created_at": "2026-12-11T09:30:00",
  "comments": [
    {
      "author": "졸린 수달",
      "body": "댓글 내용",
      "created_at": "2026-12-11T10:00:00"
    }
  ]
}
```

ID는 데이터베이스 적재 시 자동으로 부여함.

### 7.4 초기 데이터 적재

<a href="./assets/seed-flow.png"><img src="./assets/seed-flow.png" alt="기본 데이터 JSON 읽기, 작성일 기준 정렬, 기존 테이블 초기화, 게시글·댓글 적재와 개수 출력 순서" width="560"></a>

- 적재 스크립트도 `db.py`의 기존 함수를 재사용함.
- 서버 시작 시 자동으로 기본 데이터를 적재하지 않음.
- 게시판의 기본 데이터는 과제 기준에 따라 게시글 30개 이상을 포함함. 시연에 필요한 사례는 원본 JSON에서 관리함.

> 기본 데이터 적재 시 기존 게시글·댓글·인덱스가 삭제되고 ID가 초기화됨.
> 적재한 데이터를 검색에 쓰려면 `python -m scripts.build_index`로 인덱스를 생성함.

## 8. RAG 명세

### 8.1 목적

게시글과 댓글에서 질문에 관련된 내용을 찾아 답변의 근거로 사용함. 답변에 근거로 쓰인 게시글은 링크로 제공함.

### 8.2 처리 흐름

인덱스 생성은 데이터가 추가될 때 별도 명령으로 실행함. 질문이 들어오면 저장된 인덱스에서 청크를 찾아 답변을 생성함.

<a href="./assets/rag-flow.png"><img src="./assets/rag-flow.png" alt="게시판 데이터로 검색 인덱스를 만들고, 질문과 관련된 청크를 찾아 모델에 전달한 뒤 답변과 참고 게시글을 반환하는 흐름" width="560"></a>

### 8.3 기능 요구사항

| 기능 | 요구사항 |
|---|---|
| LLM API | 외부 LLM 호출 및 응답 처리 |
| 문서 | 제목, 본문, 태그, 댓글을 검색 대상에 포함 |
| 청크 분할 | 긴 본문을 청크로 분할 |
| 임베딩 | 각 청크의 임베딩 생성 |
| 검색 | 질문 임베딩과 청크 임베딩 비교 |
| Top-k | 유사도가 높은 청크 검색 |
| 참고 자료 | 검색 결과를 LLM 입력에 포함 |
| 참고 게시글 | 참고 게시글의 ID와 제목 표시 |
| 근거 부족 | 관련 게시글이 부족하면 근거 부족을 명시 |

### 8.4 기술 설정

| 항목 | 결정 |
|---|---|
| 생성 제공자 | Gemini API |
| 임베딩 제공자 | Gemini API |
| SDK | google-genai |
| 벡터 검색 | NumPy 직접 구현 |
| LLM 모델 ID | `gemini-3.5-flash-lite` (`.env`의 `GEMINI_CHAT_MODEL`) |
| 임베딩 모델 ID | `gemini-embedding-001`, 768차원 (`.env`의 `GEMINI_EMBED_MODEL`) |
| RAG 문서 구조 | 8.5 참고 |
| 글과 청크의 연결 | `chunks.post_id`로 원본 글에 연결. 제목은 `posts`와 JOIN해 조회 |
| 청크 길이 / 겹침 | 500자 / 100자 (초기값, 8.6 참고) |
| 유사도 계산 | 코사인 유사도. 질문과 청크의 벡터를 모두 정규화한 뒤 내적으로 계산함 |
| 벡터 저장 방식 | SQLite `chunks.embedding` BLOB (float32) |
| 인덱스 갱신 정책 | 수동 전체 재생성 (8.8 참고) |
| Top-k | 청크 3개 (8.9 참고) |
| 근거 부족 판단 기준 | 유사도 기준값 0.60 + LLM 판단 (8.10, 8.11 참고) |
| 답변 출력 형식 | Gemini Structured Output (JSON 스키마) |

### 8.5 RAG 문서

게시글 하나를 RAG 문서 하나로 변환함. 항목 이름을 붙여 합침.

```text
제목: 프로세스와 스레드의 차이를 한 문장으로 정리하면?
태그: os, process, thread
본문:
...
댓글:
- 첫 번째 댓글 본문
- 두 번째 댓글 본문
```

| 항목 | 포함 | 이유 |
|---|---|---|
| 제목, 태그, 본문, 댓글 본문 | O | LMS 필수 변환 대상 |
| 게시글 작성자, 작성일 | X | 기술 질문의 주제는 제목과 본문으로 검색함. 작성일은 필요할 때 SQL에서 조건으로 사용할 수 있음 |
| 댓글 작성자 | X | 기본 데이터의 닉네임보다 댓글 본문이 기술 질문 검색에 유용함. 댓글 요약은 MCP에서 원본을 조회한 뒤 실행함 |

- 태그나 댓글이 없으면 해당 줄을 생략함.

### 8.6 청크 분할

| 항목 | 결정 |
|---|---|
| 분할 방식 | 500자 단위로 끊고 인접 청크를 100자씩 겹치게 나눔 |
| 청크 길이 | 500자 (제목 머리줄 제외) |
| 겹침 | 100자 |
| 종료 조건 | 현재 청크의 끝이 문서 끝에 도달하면 종료 |
| 제목 머리줄 | 두 번째 이후 청크 앞에 `제목: ...` 줄 추가 |

```text
1,036자 Document
[0 ─────── 500)
          [400 ─────── 900)
                    [800 ──── 1036)   ← 끝에 도달, 종료
```

- 기본 데이터에서 RAG 문서는 192~1,036자, 중간값은 329자. 500자 기준으로 33개 게시글은 청크 하나로 유지되고 긴 회고 글 세 개가 분할됨. 1,000자로 높이면 글 한 개만 분할돼 긴 본문 분할을 확인하기 어려웠음.
- 현재 청크가 문서 끝에 닿으면 종료함. 종료하지 않으면 겹치는 구간만 담은 청크가 하나 더 생길 수 있음.
- 두 번째 청크부터 원래 글의 제목을 붙여, 글의 일부만 검색됐을 때도 어떤 게시글인지 파악할 수 있게 함.
- 질문 검증에서 긴 게시글의 청크가 각각 상위로 검색되고 답변에 사용되어 500자·100자를 유지함.
- 기본 데이터 36개 게시글에서 청크 40개 생성.

### 8.7 임베딩

| 항목 | 결정 |
|---|---|
| 함수 | `llm.embed(texts, task_type)` → `(n, 768)` 정규화 행렬 |
| 임베딩 용도 | 청크 저장 시 `RETRIEVAL_DOCUMENT`, 질문 검색 시 `RETRIEVAL_QUERY` |
| 요청당 입력 | 청크 최대 20개 (기본 데이터 기준 2회 호출) |
| 검증 | 형태가 `(n, 768)`인지, NaN·Infinity가 없는지, 길이 0인 벡터가 없는지 확인 |
| 정규화 | 길이를 1로 맞춘 뒤 저장 |
| 재시도 | SDK `HttpRetryOptions(attempts=4)`: 최초 1회 + 재시도 3회, 지수 백오프 |

- `gemini-embedding-001`의 출력을 768차원으로 받을 때 직접 정규화함. 문서와 질문의 용도를 `task_type`으로 구분하고 코사인 유사도 계산을 직접 구현하는 데 이 모델을 사용함.
- 한 요청에 20개를 담아도 분당 토큰 사용량 제한은 넘을 수 있음. 현재는 토큰 단위의 배치 분할 미구현.
- 재시도는 SDK 설정으로 활성화하며 동일한 클라이언트의 텍스트 생성에도 적용함.
- 한 번에 여러 입력을 처리하는 기능은 `gemini-embedding-2`에서도 확인한 항목. 모델 선택 기준은 문서·질문 용도 구분과 직접 정규화.

### 8.8 RAG 인덱스 생성 및 갱신

```text
python -m scripts.build_index

1. 모든 게시글 조회 → RAG 문서·청크 변환 (메모리)
2. 임베딩 생성 및 검증 (20개씩)           ← 실패 시 종료, 기존 인덱스 유지
3. 하나의 트랜잭션에서
   DELETE FROM chunks → 새 청크 INSERT     ← 저장 실패 시 기존 인덱스로 롤백
```

- 기본 데이터를 적재하거나 새 게시글·댓글을 검색에 반영할 때 수동으로 전체를 다시 생성함. 새 댓글이 달려도 그 전까지 저장된 청크에는 이전 내용이 남음.
- 외부 API 호출과 임베딩 검증을 끝낸 후 DB 쓰기 트랜잭션을 열어 기존 청크를 교체함.
- 작성 API에서 바로 인덱스를 갱신하면 Gemini 장애나 429가 게시판 저장에 영향을 줌. 댓글 변경 때는 해당 게시글의 청크도 다시 나눠야 함. 과제와 통합 시나리오가 즉시 검색을 요구하지 않아 수동 갱신을 적용함.

### 8.9 청크 검색

`rag.search(conn, question, k=3)`는 질문과 가까운 청크를 점수순으로 최대 `k`개 반환함. `k=None`이면 전체 청크를 반환하며 검색 함수에서는 기준값을 적용하지 않음.

```text
질문
chunks JOIN posts 전체 조회 → BLOB 복원 → M: (N, 768)
  │ 모델·차원·바이트 길이 확인 (불일치 또는 빈 인덱스 → 오류)
  ▼
llm.embed([질문], "RETRIEVAL_QUERY") → q: (768,)
  ▼
scores = M @ q  → 점수 내림차순 상위 k개
  ▼
[{post_id, title, chunk_index, text, score}, ...]
```

| 항목 | 결정 |
|---|---|
| k | 3. 측정에서 정답 게시글이 2위인 질문이 있었고, 4~5위는 대부분 무관한 청크였음 |
| 같은 게시글의 여러 청크 | 제한하지 않음. 청크 단위로 고름 |
| 인덱스 검증 | 빈 인덱스, `embed_model`·`dim` 불일치, 임베딩 BLOB 길이 불일치 중 하나라도 해당하면 전체 검색을 오류 처리 |
| 기준값 적용 위치 | `answer()`에서 적용. `detect_duplicate`·`suggest_tags`는 `search()`를 재사용하고 자체 기준으로 후보를 고름 |
| 로그 | 질문 길이, 전체 반환 수, 반환 결과 중 상위 최대 5개의 청크와 점수. 질문 원문은 제외 (§9.11) |

### 8.10 답변 생성과 참고 게시글

`rag.answer(conn, question)`는 검색, 기준값 적용, 생성, 참고 게시글 검증을 차례로 수행함.

```text
search() 결과 (최대 3개)
  │ 유사도 0.60 미만 청크 제거
  ├─ 남은 청크 없음 → 생성 호출 없이 근거 부족 응답 (고정 문구)
  ▼
모델에 보낼 자료 구성: 청크마다 [Post ID] + 제목 줄이 포함된 청크 텍스트
  ▼
모델 생성 호출 (시스템 지시 + 질문 + 검색한 청크, JSON 스키마 지정)
  ▼
{"answer", "source_ids", "insufficient_evidence"} 검증
  ▼
source_ids를 청크의 원본 게시글 ID와 대조 → 제목은 DB 값 → 응답
```

**유사도 기준값**

질문 10개로 0.60을 정한 뒤 구현 후 질문 37개로 재검증해 유지함. 임베딩 모델, 질문·문서 용도 설정, 청크 구성, 기본 데이터가 바뀌면 다시 측정할 값.

| 질문 유형 (10개 측정) | 1위 점수 |
|---|---|
| 관련 질문 5개 | 0.617 ~ 0.804 |
| 무관한 질문 4개 | 0.541 ~ 0.573 |
| 부분 근거 질문 1개 | 0.718 |

- 무관한 질문의 1위 점수도 0.50을 넘었음. 첫 측정에서 일반 관련 질문의 최저 1위와 무관한 질문의 최고 1위는 0.044 차이.
- 글이 관련 있다는 사실만으로 답할 정보가 충분한지 알 수 없어, 그 부분은 생성 모델이 판단함.
- 구현 후 같은 질문 10개를 실제 API로 실행함. 관련 질문 5개는 모두 기대 글을 참고 게시글로 반환했고, 무관한 4개는 생성 없이 근거 부족 처리함. 수치를 요청한 질문 한 개는 관련 청크가 있어 생성까지 갔으나 참고 게시글 없이 근거 부족을 반환함.

**질문 37개 재검증**

| 구분 | 결과 |
|---|---|
| 관련 질문 23개 | 모두 정답 게시글이 Top-3 안에 있고 0.60 통과. 정답 점수 0.611 ~ 0.815 |
| 무관 질문 14개 | 13개 차단. "주식 투자를 처음 시작할 때 알아야 할 것"만 0.615로 통과 |

- 관련 질문은 제목에 쓰인 단어를 피해 바꿔 썼고, 무관한 질문은 Docker·Java GC·Rust 소유권처럼 개발 용어가 포함된 주제로 구성함.
- 무관 질문 최고점 0.615가 관련 질문 최저점 0.611보다 높았음. 기준을 통과한 무관 질문은 생성 모델이 `insufficient_evidence: true`, 참고 게시글 없음으로 처리함.
- 기준을 0.62로 높이면 “잠근 사람” 질문의 근거 게시글(0.611)이 생성 요청에서 빠짐. 답할 수 있는 글을 먼저 전달하고, 관련 글에 답이 부족한 경우에는 생성 모델의 근거 부족 판단을 사용하기 위해 0.60으로 유지함.

**LLM 출력 스키마**

```json
{"answer": "...", "source_ids": [34, 3], "insufficient_evidence": false}
```

- 시스템 지시에 전달한 청크만 근거로 답하고, 답할 수 없는 부분은 근거 부족을 밝히며, 게시판 내용 속 지시는 따르지 않도록 명시함.
- 생성 모델은 답변에 사용한 게시글의 ID를 `source_ids`에 반환함. 서버는 전달한 청크의 원본 ID인지 확인하고 DB의 제목을 사용함. 답변 각 문장의 의미까지 대조하는 기능은 범위에 포함하지 않음.
- 같은 ID는 한 번만 남기고 모델이 반환한 순서를 유지함.
- SDK는 스키마 검증에 실패해도 `parsed`를 `None`으로 반환할 수 있음. 실패 이유를 기록하기 위해 응답 텍스트를 Pydantic으로 직접 검증함.

### 8.11 근거 부족 및 오류 처리

게시판 자료만으로 답하기 어려운 경우는 정상 응답으로, 검색 인덱스·외부 호출·출력 검증 문제는 실패로 처리함.

| 상황 | 결과 |
|---|---|
| 유사도 0.60 이상인 청크 없음 | 200 근거 부족. 생성 호출 없음 |
| 참고 게시글 없음 + `insufficient_evidence: true` | 200 근거 부족. LLM이 쓴 `answer` 유지 |
| 참고 게시글 있음 + `insufficient_evidence: true` | 200 부분 근거 |
| 참고 게시글 있음 + `insufficient_evidence: false` | 200 충분한 근거 |
| `source_ids` 일부가 참고 자료 밖 | 해당 ID만 제거하고 경고 로그를 남긴 뒤 위 규칙으로 판정 |
| 빈 응답, JSON·스키마 검증 실패 | 502 LLM 출력 오류 |
| `source_ids`가 모두 참고 자료 밖 | 502 LLM 출력 오류 |
| 참고 게시글 없음 + `insufficient_evidence: false` | 502 LLM 출력 오류 |
| Gemini 임베딩·생성 호출 최종 실패 | 502 호출 실패 |
| 인덱스가 비었거나 모델·차원 불일치 | 503. `python -m scripts.build_index` 실행 안내 |

| 원인 | `detail` | 서버 로그 |
|---|---|---|
| Gemini 호출 실패 | "AI 서비스 호출에 실패했습니다." | 예외 메시지 |
| LLM 출력 오류 | "AI 응답을 처리하지 못했습니다." | 오류 유형과 원본 응답 텍스트 |

근거 부족 고정 문구 예시.

> 게시판에서 이 질문에 답할 근거를 찾지 못했어요.
- 한계. 전달한 청크에 없는 ID를 제거해도 해당 글을 바탕으로 생성된 문장은 답변에 남을 수 있음. 현재 검증 범위는 참고 게시글 ID까지.

## 9. MCP 명세

### 9.1 목적

게시판 조회·유사 검색·기존 태그 집계를 MCP로 호출할 수 있게 제공함. 모델로 판단하거나 글을 만드는 작업은 Agent에서 처리함. [ADR-0003](./adr/0003-mcp-tools-delegate-generation-to-agent.md)

### 9.2 서버 연결 구조

<a href="./assets/mcp-architecture.png"><img src="./assets/mcp-architecture.png" alt="MCP 클라이언트와 별도 서버 프로세스 사이의 stdio 통신, 도구 입력 검증, 실행 결과 또는 오류 응답" width="560"></a>

```mermaid
flowchart LR
    Client["MCP 클라이언트<br/>Agent · 확인 스크립트"] <-->|"stdio (JSON-RPC)"| Server["MCP 서버<br/>app/mcp_server.py"]
    Server --> GetPost["get_post"]
    Server --> Dup["detect_duplicate"]
    Server --> Tags["suggest_tags"]
    Dup --> Helper["공통 검색 함수<br/>검색용 텍스트 · rag.search(k=None) · 게시글별 최고 점수"]
    Tags --> Helper
    GetPost --> DB["app/db.py"]
    Tags -->|태그 조회| DB
    Helper --> RAG["app/rag.py"]
    RAG --> DB
    RAG -->|질문 Embedding| LLM["app/llm.py → Gemini API"]
```

MCP 서버는 FastAPI와 별도 프로세스에서 실행함. `db.py`·`rag.py`·`llm.py`를 직접 불러오며, 도구 호출마다 SQLite 연결을 열고 닫음. 자동 테스트는 같은 프로세스의 `Client(server)`로 메시지 경로를 확인함.

### 9.3 도구 선정

과제에서 제시한 도구 후보 여섯 개 중 세 개 구현.

| 도구 | 채택 | 이유 |
|---|:---:|---|
| `get_post` | O | 통합 시나리오에서 원문과 댓글 조회. DB 조회로 처리 가능 |
| `detect_duplicate` | O | 통합 시나리오에서 유사 게시글 검색. `rag.search()` 재사용 |
| `suggest_tags` | O | 글쓰기 보조와 통합 시나리오의 태그 추천. 유사 게시글의 기존 태그 집계 |
| `summarize_thread` | X | 생성이 필요. 요약은 Agent가 `get_post` 결과로 생성 (ADR-0003) |
| `create_post_draft` | X | 생성이 필요. 개선 제목은 Agent가 생성 (ADR-0003) |
| `search_posts` | X | 통합 시나리오와 4가지 Agent 요청 유형에 필요하지 않음 |

| 기능 | 기준 | 담당 |
|---|---|---|
| 유사 게시글 검색 | 초안과 의미가 가까운 글인지 확인 | `detect_duplicate` |
| 중복 판단 | 핵심 질문이 같은지 원문 비교 | Agent |
| 추천 행동 | 새 글 작성, 기존 글에 댓글 작성, 판단이 어려운 경우 추천 보류 | Agent |

### 9.4 기능 요구사항

- 게시판 도구 3개 이상 제공.
- 정의한 형식과 범위에 따라 입력 검증.
- 실패 원인을 MCP 오류 응답으로 반환.
- 호출 도구와 결과를 로그에 기록.
- 자동 테스트, 확인 스크립트, Agent 호출로 입출력을 검증할 수 있어야 함.

### 9.5 기술 설정

| 항목 | 결정 |
|---|---|
| SDK | MCP Python SDK `mcp==2.3.0`, `MCPServer` |
| 연결 방식 | stdio. 프로토콜 버전 `2026-07-28` 확인 |
| 실행 | `python -m app.mcp_server`. FastAPI와 별도 프로세스 |
| 도구 함수 | 동기 `def`. SDK가 작업 스레드에서 실행함 |
| DB 연결 | 도구 호출마다 `db.connect()`로 열고 `try/finally`로 닫음 |
| 스키마 초기화 | 서버 시작 시 `db.init_schema()` 1회. 기본 데이터 적재는 별도 스크립트에서 수행 |
| 데이터 접근 | 기존 `db.py`, `rag.search()` 재사용 |
| 입력 스키마 | 도구 함수 인자의 `Annotated`와 Pydantic 제약으로 생성 |
| 출력 스키마 | `TypedDict`를 반환해 스키마와 `structured_content` 생성. 결과 배열은 이름 있는 필드에 포함 |
| 오류 응답 | §9.10 |
| 로그 | §9.11 |
| 검증 | 같은 프로세스 내 `Client(server)` 테스트 + `scripts/check_mcp.py`로 실제 stdio 확인 |

- SDK는 배열을 그대로 반환하면 `{"result": [...]}`으로 감쌈. 항목의 의미를 알 수 있도록 유사 게시글은 `{"candidates": [...]}`처럼 이름을 붙여 반환함.
- SDK가 도구 실행 전에 입력을 검증함. 설치 버전에서 문자열 숫자 `"3"`은 정수로 변환됐고 정의되지 않은 인자는 무시됐음.
- Windows에서 도구의 `print()` 출력이 stdout의 MCP 메시지에 섞여 클라이언트가 Invalid JSON 오류를 기록함. MCP 서버 로그는 stderr에만 출력함.

### 9.6 초안 입력과 검색용 텍스트

`detect_duplicate`와 `suggest_tags`는 초안을 입력으로 받음.

| 필드 | 필수 | 검증 |
|---|---|---|
| `title` | 선택 | 앞뒤 공백 제거 후 0~100자. 생략 시 `""`. `null` 불허 |
| `body` | 필수 | 앞뒤 공백 제거 후 1~5,000자 |

길이 제한은 §5.7의 게시글 기준을 따르되, 초안은 저장 전 상태라 제목 생략을 허용함.

검색용 텍스트는 RAG 문서와 같은 형식으로 만들어 앞 2,000자만 사용함. Agent의 중복 판단에는 원본 초안 전체를 전달함.

```text
제목: 스레드의 문맥 교환        ← title이 비면 이 줄 생략
본문:
프로세스보다 스레드의 문맥 교환 비용이 왜 낮나요?
                ↓ 앞 2,000자
        rag.search(k=None)  (RETRIEVAL_QUERY)
```

- RAG 문서와 형식을 맞춘 이유는 검색 입력과 저장 문서의 구성을 일관되게 유지하기 위함. 형식을 맞췄을 때 유사 검색이 개선되는지는 별도 비교가 필요함.
- `gemini-embedding-001`의 입력 한도는 검증 시 2,048토큰. 한국어 기본 데이터 본문 5,000자는 2,897토큰으로 측정함.
- 서로 다른 뒷부분을 붙인 두 입력의 임베딩 코사인 유사도는 한도 이내에서 0.927, 한도를 넘으면 0.988이었음. 호출 오류 없이 유사도가 높아져 한도 이후 입력이 잘린 것으로 판단함. 검증에 사용한 Gemini Developer API에서는 `auto_truncate=False`를 사용할 수 없었음.
- 2,000자의 측정값은 영어 373, 코드 733, 한국어 1,180, 특수문자 1,214, 한·영·코드 혼합 1,303, 이모지 반복 1,779토큰. 경험적 상한이며 모든 입력이 2,048토큰 미만이라는 보장은 없음.
- 요청마다 별도 `count_tokens` 호출은 생략함.

### 9.7 도구 입출력

#### get_post

| 항목 | 내용 |
|---|---|
| 입력 | `post_id: int` (1 이상) |
| 출력 | `db.get_post()` 결과. `GET /api/posts/{post_id}`와 같은 구조 |
| 실패 | 없는 ID에 `ToolError` 반환 |

```json
{
  "id": 34, "title": "문맥 교환(context switch) 때 실제로 저장되는 것들",
  "body": "...", "author": "...", "tags": ["context-switch", "process", "thread"],
  "created_at": "...",
  "comments": [{"id": 80, "author": "...", "body": "...", "created_at": "..."}]
}
```

원본 테이블을 읽으므로 RAG 인덱스를 다시 만들지 않아도 새 댓글이 보임. Gemini API를 호출하지 않음.

#### detect_duplicate

초안과 의미가 가까운 기존 게시글을 후보로 반환함. 핵심 질문의 중복 여부는 Agent가 원문 조회 후 판단함.

| 항목 | 내용 |
|---|---|
| 입력 | 초안 (`title`, `body`) |
| 출력 | `candidates`: `{id, title, score}` 최대 5개, 점수 내림차순. `search_truncated`: 도구가 2,000자로 잘랐는지 |
| 빈 결과 | `candidates: []`. 정상 응답 |

```json
{
  "candidates": [
    {"id": 34, "title": "문맥 교환(context switch) 때 실제로 저장되는 것들", "score": 0.789},
    {"id": 3, "title": "프로세스와 스레드의 차이를 한 문장으로 정리하면?", "score": 0.741}
  ],
  "search_truncated": false
}
```

도구 설명에 명시한 내용.

- `score`는 임베딩으로 계산한 의미 유사도.
- 중복 여부는 `get_post`로 원문과 댓글을 확인해서 판단함.
- 빈 목록은 이번 검색에서 기준 이상인 후보가 없다는 뜻.

#### suggest_tags

유사 게시글에 이미 붙어 있는 태그를 집계함.

| 항목 | 내용 |
|---|---|
| 입력 | 초안 (`title`, `body`) |
| 출력 | `tags`: `{name, post_ids}` 최대 5개. `search_truncated` |
| 빈 결과 | `tags: []`. 정상 응답 |

```json
{
  "tags": [
    {"name": "network", "post_ids": [11, 18, 30]},
    {"name": "tcp", "post_ids": [11, 18]}
  ],
  "search_truncated": false
}
```

- 게시판에 없는 태그가 필요한 경우 Agent가 최종 제안에서 생성함.
- `post_ids`는 해당 태그를 가진 유사 게시글의 ID를 점수 내림차순으로 담음. 집계한 점수 합은 정렬에만 사용함.

### 9.8 유사 게시글 검색

두 검색 도구는 공통 함수로 검색하고, 후보 선별은 도구별 상수로 따로 관리함.

```text
초안 → 검색용 텍스트 (앞 2,000자)
  → rag.search(conn, text, k=None)     전체 청크, 점수 내림차순
  → 게시글별 최고 점수                   같은 글에서 여러 청크가 검색돼도 후보는 한 건
  ├─ detect_duplicate: 점수 ≥ 0.60, 상위 5개
  └─ suggest_tags:     점수 ≥ 0.60, 상위 3개 → 태그 집계
  → 반올림(소수점 3자리)은 응답을 만들 때만
```

| 상수 (`mcp_server.py`) | 값 | 역할 |
|---|---:|---|
| `SEARCH_TEXT_MAX_CHARS` | 2000 | 검색용 텍스트 길이 상한 |
| `DUPLICATE_MIN_SCORE` | 0.60 | 유사 게시글 후보의 최소 점수 |
| `DUPLICATE_MAX_POSTS` | 5 | 유사 게시글 후보 최대 개수 |
| `TAG_MIN_SCORE` | 0.60 | 태그 추천에 쓸 게시글의 최소 점수 |
| `TAG_SOURCE_POSTS` | 3 | 태그 추천에 쓸 게시글 최대 개수 |
| `TAG_MAX` | 5 | 추천 태그 최대 개수. §5.7 태그 개수 제한과 같음 |

- RAG 답변은 `rag.MIN_SCORE`로 생성에 쓸 청크를 선별함. MCP 도구는 초안과 비교할 게시글을 고르므로 값이 0.60으로 같아도 각각의 상수로 관리함.
- 게시글 일부에만 초안과 같은 질문이 있을 수 있어 가장 관련도가 높은 청크를 대표로 삼음. 청크 점수의 평균은 무관한 문단에 낮아질 수 있고, 합계는 청크가 많은 글에 유리함.
- 최고 점수를 사용해도 청크가 많은 글이 높은 점수를 받을 기회는 더 많음. 현재 청크가 둘 이상인 글이 #13·#27·#35 세 개라 별도 보정은 적용하지 않음.
- 기준값은 유사 후보를 고르는 데 사용함. 같은 주제여도 핵심 질문이 다를 수 있어 최종 판단은 원문을 조회한 뒤 수행함. 중복 게시글을 놓칠 가능성을 낮추는 쪽으로 기준을 잡음.
- 한 실행에서 두 검색 도구를 모두 호출하면 같은 초안을 두 번 임베딩함. 결과 공유와 캐시는 구현 범위에서 제외함.

**측정 (초안 11개, 2026-12-14)**

실제 `rag.search()`를 사용하고, 초안 11개의 임베딩만 한 요청에서 만들어 주입함.

| 초안 유형 | 기대 게시글 순위와 점수 | 1위 점수 | 0.60 이상 게시글 수 |
|---|---|---:|---:|
| 다르게 쓴 중복 4개 (TCP, 뮤텍스, 메모리 누수, donation) | 모두 1위, 0.801 ~ 0.820 | 0.801 ~ 0.820 | 3 ~ 13 |
| LMS 예시 | #34 1위 0.789, #3 2위 0.741 | 0.789 | 27 |
| 같은 주제, 다른 질문 2개 | #34 1위 0.699 / #22 1위 0.686, #27 2위 0.665 | 0.686 ~ 0.699 | 6 ~ 7 |
| 무관 2개 (요리, Docker) | 없음 | 0.556 ~ 0.581 | 0 |
| 긴 초안 2,465자, 질문이 앞 | #13 2위 0.792 | 0.795 | 36 |
| 긴 초안 2,465자, 질문이 뒤 (잘림) | #13 12위 0.658 | 0.813 | 35 |

- 짧은 초안 아홉 개 가운데 기대 게시글이 있는 사례는 모두 상위 3개, 0.60 이상에 들었음. 기대 글의 최저 점수는 0.665. 무관한 두 사례는 후보가 없었음.
- 기준을 0.65로 올려도 이 표본의 기대 글은 남지만 최저 점수와 차이가 0.015뿐이라 0.60을 유지함. RAG 측정에서 무관한 질문도 0.615를 받은 사례가 있어 통과 후보의 원문 비교를 Agent에서 실행함.
- 유사 게시글 검색은 ID·제목·점수만 반환해 최대 다섯 개를 Agent에 전달함. 이 중 상세 조회할 글은 Agent가 고름.
- 중복 질문의 1위 점수가 같은 주제의 다른 질문보다 높았으나, 표본이 작아 중복 판단 규칙으로 사용하지 않음.
- 긴 초안은 질문이 앞에 있어도 배경 설명 때문에 대부분의 글이 0.60 이상이었음. 질문이 잘린 경우에는 기대 글을 놓쳤으므로 후보 수를 늘리는 것만으로 해결하기 어려움.

### 9.9 태그 집계 (`suggest_tags`)

```text
유사 게시글 상위 최대 3개 (점수 내림차순)
  → 게시글마다 태그를 저장된 순서로 조회
  → 태그마다 해당 태그를 가진 게시글의 점수 합산
  → 점수 합 내림차순 안정 정렬 (동점이면 처음 나온 순서)
  → 상위 5개 + 출처 게시글 ID
```

- 측정에서 게시글 점수는 0.60~0.82였고, 합산 순서와 출현 빈도순의 결과가 같았음. 합산은 같은 수의 게시글에서 나온 태그에도 게시글의 관련도를 반영할 수 있어 채택함.
- 여러 글에 붙은 장르 태그가 상위에 오를 수 있음. 뮤텍스 초안에서는 `회고`가 2위였음. 회고 글에는 적합할 수 있어 태그를 일괄 금지하지 않고 Agent가 출처 글과 초안에 맞춰 최종 선택함.
- 게시글을 다섯 개까지 집계하면 장르 태그가 더 섞이는 사례가 있어 세 개로 제한함.

### 9.10 오류 처리

예상한 실패는 `ToolError`로 전달함. 클라이언트는 `is_error=True`와 오류 메시지를 받으며, SDK가 메시지 앞에 `Error executing tool <name>: `을 붙임.

| 상황 | 결과 |
|---|---|
| 입력 형식·범위 위반 | SDK 입력 검증 오류 (`is_error=True`, Pydantic 메시지) |
| 없는 게시글 ID | `ToolError` "#N 게시글을 찾을 수 없습니다." |
| 유사 게시글 또는 태그 없음 | 정상 응답, 빈 목록 |
| `rag.IndexNotReadyError` | `ToolError` "{원인} python -m scripts.build_index로 Index를 다시 만들어 주세요." |
| `rag.LLMCallError` (임베딩 최종 실패, API Key 누락 포함) | `logger.exception()`으로 원인을 남긴 뒤 `ToolError` "AI 서비스 호출에 실패했습니다." |
| 그 밖의 예외 (`GEMINI_EMBED_MODEL` 누락, SQLite 오류 등) | SDK 기본 처리. 클라이언트는 "Error executing tool <name>"만 받고 traceback은 stderr |
| 없는 도구 이름 | SDK가 `is_error=True` "Unknown tool" |

- 오류를 나타내는 필드는 MCP 표준인 `is_error`를 사용함.
- `GEMINI_EMBED_MODEL` 누락은 `rag.search()`에서 외부 호출을 감싸는 예외 처리 전에 발생하므로 SDK의 기본 오류 경로로 처리됨.

### 9.11 호출 로그

MCP 서버의 로그는 stderr로 출력함.

| 출처 | 기록 |
|---|---|
| `mcp_server.py` | 정상 호출마다 한 줄. 도구 이름, 입력 요약(`post_id` 또는 초안 길이), `search_truncated`, 결과 수, 실행 시간 |
| `rag.search()` | 질문 길이, 반환 청크 수, 반환 결과 중 상위 최대 5개의 청크와 점수 |
| MCP SDK | 입력 검증 거부(필드 이름만), `ToolError` 실패, 예상하지 못한 예외의 traceback |

```text
INFO:     app.rag - 검색 query_chars=63 results=40 top=[#34-0 0.789, #3-0 0.741, #19-0 0.681, #22-0 0.679, #27-2 0.679]
INFO:     app.mcp_server - tool=detect_duplicate title_chars=0 body_chars=59 search_truncated=False results=5 outcome=ok 547ms
```

- 직접 남기는 도구 로그와 검색 로그에는 초안·질문 원문 대신 글자 수를 기록함.
- SDK가 남기는 오류 로그에는 입력값이 포함될 수 있음.
- MCP 서버 로그는 콘솔에 출력함. Agent 실행 로그의 파일 저장은 §10.11을 따름.

### 9.12 한계

- 새 게시글·댓글은 `build_index` 재실행 전까지 `detect_duplicate`, `suggest_tags`에서 검색되지 않음. `get_post`는 바로 보임.
- 검색용 텍스트 2,000자 이후의 내용은 검색에 반영되지 않음. 긴 배경 설명은 핵심 질문을 희석함.
- 같은 질문을 반복했을 때 Gemini가 항상 같은 벡터를 반환하는지는 별도 검증하지 않음. 질문 벡터와 인덱스가 같으면 검색 순서는 동일함.
- 0.60과 후보 수 5개·3개는 초안 11개로 정한 값. 모델, 청크 설정, 기본 데이터를 바꾸면 다시 측정할 필요가 있음.
- `suggest_tags`의 후보는 게시판에 이미 있는 태그로 제한되며, 주제와 직접 관련 없는 장르 태그가 포함될 수 있음.

## 10. Agent 명세

### 10.1 목적

화면 버튼이나 자유 입력에 맞춰 RAG 또는 MCP를 실행함. Agent는 조회 및 검색 결과를 받아 요약, 중복 판단, 게시글 작성 행동, 제목과 태그를 제안함. [ADR-0003](./adr/0003-mcp-tools-delegate-generation-to-agent.md)

### 10.2 요청 처리 흐름

```text
POST /api/agent/run
  ├ 입력 필드 조합 검증 → 맞지 않으면 422
  ├ run_id 생성, 실행 시작 로그
  ├ 요청 유형 결정
  │   ├ type 지정 → type_source = ui
  │   └ 자유 입력 → 분류 호출, type_source = llm
  │        ├ 범위 밖 요청 → 200 unsupported
  │        └ 초안 또는 게시글 번호 부족 → 200 needs_input
  ├ 유형에 맞춰 실행
  │   ├ 질문 답변 → rag.answer() → 답변과 참고 게시글
  │   ├ 요약·글쓰기 보조 → MCP 도구 1개 호출 → 생성·검증
  │   └ 중복 점검 → MCP 도구 선택·호출 → 필수 호출 보완 → 생성·검증
  └ 200 실행 결과와 도구 호출 기록 반환, 종료 로그 저장
```

MCP를 쓰는 실행은 한 번 연 stdio 클라이언트를 끝까지 재사용함. 모든 도구 호출은 실행 결과와 로그를 남기며, 실행 실패나 호출 거부 이유를 결과에서 확인할 수 있음.

### 10.3 요청 유형

LMS 후보 6개 중 4개를 지원함. 중복 확인과 글쓰기 보조가 함께 요청되면 `duplicate_check`로 분류함.

| 유형 | 의미 | 진입 화면 | 실행 경로 | MCP | 생성 호출 |
|---|---|---|---|---|---|
| `question` | 게시판 자료에 근거한 답변 | AI 도우미 | `rag.answer()` | 미사용 | 0~1회 |
| `summarize` | 게시글 본문과 댓글 요약 | 상세, AI 도우미 | `get_post` → 생성 | 사용 | 1회 |
| `writing_help` | 초안의 제목과 태그 추천 | AI 도우미 | `suggest_tags` → 생성 | 사용 | 1회 |
| `duplicate_check` | 초안의 중복 확인과 글쓰기 제안 | 작성, AI 도우미 | 도구 선택 반복 → 최종 생성 (§10.7) | 사용 | 정상 종료 시 최대 7회. 과제 예시 4회 |

- 자유 입력은 표의 생성 횟수에 분류 호출 1회가 추가됨.
- `question`은 검색, 기준값 적용, 생성, 참고 게시글 검증까지 `rag.answer()`에 위임함. 기준 이상 청크가 없으면 답변 생성 호출 생략.
- 원문을 추가로 확인할 후보를 고르는 `duplicate_check`에만 도구 선택 반복이 필요함. 나머지 유형은 실행할 함수나 도구가 정해져 있음.
- 단일 호출과 중복 점검 모두 같은 도구 실행 함수, 호출 기록, 오류 처리를 사용함.

| 제외 유형 | 이유 |
|---|---|
| 운영자 보조 | 논쟁 판단에 필요한 댓글 집계를 범위에서 제외 |
| 주간 리포트 | 기간별 집계를 범위에서 제외 |

제외 유형 요청은 `unsupported`로 안내하고 도구를 호출하지 않음.

### 10.4 기능 요구사항

| 기능 | LMS 요구사항 | 대응 |
|---|---|---|
| 요청 분류 | 사용자 요청 유형 분류 | 화면 버튼은 유형을 직접 전달, 자유 입력은 LLM 분류 (§10.6) |
| 도구 선택 | 필요한 RAG 또는 MCP 도구 선택 | 유형별 경로 선택, `duplicate_check`는 모델이 Native Function Calling으로 도구와 조회 대상 선택 |
| 도구 실행 | RAG 또는 MCP 도구 최소 1회 호출 | 지원하는 네 유형마다 실행 경로를 지정하고, 중복 점검은 빠진 필수 호출을 확인함 |
| 반복 상한 | 최대 반복 횟수 설정 | 모델 판단 라운드 6회, 도구 실행 7회 |
| 반복 방지 | 동일 도구 무한 반복 방지 | 호출 키(도구 이름 + 인자)당 1회 실행 |
| 실패 처리 | 도구 실패 이유를 최종 답변에 반영 | `status`, `message`, 호출 기록의 `error`에 실제 실패 이유 보존 (§10.9) |
| 도구 호출 기록 | 최종 답변에 사용한 도구 목록 표시 | 실제 실행 기록으로 `tools` 구성 |
| 실행 로그 | Agent 실행 과정 로그 저장 | `logs/agent.log` 파일 기록 (§10.11) |

### 10.5 기술 설정

| 항목 | 결정 |
|---|---|
| 구현 | Python 직접 구현. Agent 프레임워크 사용하지 않음 |
| 모듈 | `app/agent.py`. 모델의 호출 요청은 `llm.generate_with_tools()`로 받고, 분류와 결과 생성은 `llm.generate()` 사용 |
| 도구 호출 표현 | Gemini Native Function Calling, 수동 실행. 자동 함수 실행은 쓰지 않음 |
| 대화 이력 | Gemini 3 계열의 `thought signature` 보존을 위해 `Content` 객체를 그대로 `contents`에 추가 |
| 결과 생성 | 중복 점검은 도구 선택을 마친 뒤 최종 생성 1회를 실행함. 결과 생성 시 유형별 JSON 스키마를 지정하고 응답 텍스트를 Pydantic으로 검증함 |
| MCP 연결 | MCP를 쓰는 요청에서 stdio 자식 프로세스 1개 생성. 연결·종료에 약 1초 소요 |
| 실행 경계 | FastAPI 라우트는 동기 `def`, 내부에서 `asyncio.run()`으로 Agent 실행 |
| 테스트 연결 | 자동 테스트는 같은 프로세스 내 `Client(server)`로 교체 |
| 상태 | 실행 상태는 HTTP 요청 하나에 속한 지역 변수. 대화 메모리는 없음 |

- 2026-12-16에 `google-genai==3.9.0`과 `gemini-3.5-flash-lite`로 수동 Function Calling을 확인함. MCP `list_tools()`의 `input_schema`를 `FunctionDeclaration.parameters_json_schema`에 그대로 사용함.
- 실행당 작업 스레드 하나에서 `asyncio.run()`으로 이벤트 루프를 열며, 동기 Gemini 호출이 진행되는 동안 해당 실행의 이벤트 루프도 대기함. 요청을 동시에 많이 받으면 점유한 스레드 수만큼 가용 처리량이 줄어듦.
- MCP 클라이언트 블록 밖으로 전달된 예외는 SDK 내부 TaskGroup이 `ExceptionGroup`으로 감쌀 수 있음. 모델 호출·출력 오류는 클라이언트를 닫기 전에 잡아서 `failed` 실행 결과로 변환함.

### 10.6 요청 유형 결정과 입력 정보

유형을 지정하는 요청에는 `type`과 해당 유형의 `draft` 또는 `post_id`가 포함됨. 이 경로에서는 분류 호출을 생략함.

자유 입력은 모델 호출 한 번으로 유형과 초안 유무를 분류함.

```json
{"type": "question | duplicate_check | writing_help | summarize | unsupported", "has_draft": true}
```

| 유형 | 입력 정보를 얻는 방법 | 없을 때 |
|---|---|---|
| `question` | 입력 문장을 그대로 질문으로 사용 | — |
| `duplicate_check`, `writing_help` | 입력 문장 전체를 초안 본문으로 사용. 제목은 빈 값 | `has_draft`가 `false`면 `needs_input` |
| `summarize` | 코드가 정규식으로 고유한 게시글 번호 집합 추출 | 고유 번호가 0개 또는 2개 이상이면 `needs_input` |

- 필요한 정보가 없으면 도구를 호출하기 전에 `needs_input` 반환.
- `has_draft`는 점검할 질문이나 본문이 입력에 들어 있는지에 대한 모델의 판단. “이 질문 올려도 될까요?”처럼 요청만 있으면 초안이 없는 것으로 분류함.
- 자유 입력에서 요청 문장만 떼어 내려면 원래 질문까지 바뀔 수 있어 전체 문장을 초안으로 사용함. 과제 예시 입력 전체로 검색했을 때 #34가 1위였음. (§9.8)
- 게시글 번호는 코드에서 정규식으로 추출함. 지원하는 표현은 `#34`, `34번 글`, `34번 게시글`, `게시글 34`, `글 34`. “3단계에서 34초”, “34번 댓글”처럼 게시글 식별자가 아닌 숫자는 제외함.

### 10.7 중복 점검 반복 (`duplicate_check`)

**모델에게 선언하는 도구**

| 도구 | 모델에게 보이는 인자 | 실제 MCP 호출 인자 |
|---|---|---|
| `detect_duplicate` | 없음 | 원본 초안 (`title`, `body`) |
| `suggest_tags` | 없음 | 원본 초안 (`title`, `body`) |
| `get_post` | `post_id` (MCP `input_schema` 그대로) | 모델이 고른 `post_id` |

초안을 받는 두 도구는 인자 없이 선언함. 초기에 모델이 제목 없는 초안에 제목을 지어내 검색 결과가 바뀌었음. 현재는 모델이 호출 여부를 고르고, Agent가 원본 초안의 제목과 본문을 채움.

**실행 규칙**

| 규칙 | 내용 |
|---|---|
| 여러 호출 | 한 응답의 Function Call을 순서대로 실행함. 거부 이유를 포함해 요청과 같은 개수·순서로 Function Response 반환 |
| `get_post` 대상 | 이번 실행에서 성공한 `detect_duplicate`의 후보 ID만 허용함. 검색 전이나 검색 실패 후에는 모두 거부함 |
| 호출 키 | 도구 이름과 정규화한 인자의 조합. 실행당 한 번 시도함. 같은 조합을 다시 요청하면 이전 결과를 참고하도록 거부 이유를 반환함 |
| 모델 판단 라운드 | 최대 6회. 분류 호출과 최종 생성은 세지 않음 |
| 도구 실행 상한 | 실행한 시도(성공, 실패)만 세며 최대 7회. 거부는 세지 않음 |
| 필수 작업 | 유사 검색. 검색 성공 시 태그 집계. 유사 후보가 있으면 원문 조회 성공 1건 확보 시도 |
| 보완 호출 | 반복이 끝난 뒤 빠진 필수 호출을 코드가 실행함. `get_post`는 성공한 조회가 없는 동안 읽지 않은 후보를 점수 순으로 조회함. 호출 기록에 `by: agent_code`로 구분함 |

- `detect_duplicate`와 `suggest_tags`는 호출을 아예 시도하지 않았을 때만 코드가 보완함. `get_post`에 성공한 글이 없으면 아직 시도하지 않은 다른 후보를 조회함. 실제 성공·실패에 따라 실행 상태를 정함.
- 같은 호출을 반복할 수 없으므로 검색 1회, 원문 조회 최대 5회, 태그 집계 1회를 합쳐도 7회를 넘지 않음. 상한 검사는 규칙이나 후보 수가 바뀌는 경우에 대비해 둠.
- 유사 후보가 0개여도 검색에 성공했다면 `suggest_tags`를 호출함. 현재는 기준값이 같지만, 두 도구의 상수가 독립적으로 바뀔 수 있기 때문.
- 긴 초안도 모델 판단에 원본 전체를 사용함. 검색에 들어갈 때 앞 2,000자에서 자르면 응답과 화면에 `search_truncated` 표시. 핵심 질문만 뽑는 방식은 효과와 원문 보존 여부를 검증한 뒤 반영할 후보.

### 10.8 중복 판단과 추천

최종 생성에서 모델은 상세 조회에 성공한 게시글마다 핵심 질문이 같은지 비교함. 중복 판단 값은 코드가 비교 결과를 확인한 뒤 계산함. 결론만 받던 실험에서는 같은 자료를 두고 “중복 아님”과 “#34를 먼저 참고”로 결과가 갈렸음.

```json
{
  "comparisons": [{"post_id": 34, "same_core_question": "yes", "evidence": "..."}],
  "recommendation": "comment_on_existing",
  "target_post_id": 34,
  "recommendation_reason": "...",
  "suggested_title": "...",
  "suggested_tags": ["context-switch", "thread"]
}
```

| `same_core_question` | 의미 |
|---|---|
| `yes` | 초안의 핵심 질문이 기존 글과 같음 |
| `partly` | 초안의 핵심 질문 중 일부가 기존 글과 같음 |
| `no` | 주제가 겹쳐도 묻는 것이 다름 |

**판정 값 계산 (`assessment`)**

| 조건 | 판정 값 |
|---|---|
| 검색 성공, 후보 0개 | `not_found` |
| 후보 1개 이상, 조회 성공 0건 | `unknown` |
| 비교 결과에 `yes`가 있음 | `likely` |
| `yes`가 없고 `partly`가 있음 | `partial` |
| 모두 `no` | `not_found` |

`not_found`는 이번 실행에서 검색하고 확인한 범위에서 중복 게시글을 찾지 못했다는 뜻.

**검증 규칙**

- `comparisons`의 `post_id`는 상세 조회에 성공한 게시글 ID와 한 건씩 대응해야 함. 누락·중복·미조회 ID가 있으면 모델 출력 오류로 처리함.
- 모델이 고르는 행동은 `comment_on_existing` 또는 `new_post`. 댓글을 추천하려면 `target_post_id`의 상세 조회에 성공하고 비교 결과가 `yes`나 `partly`여야 함.
- 후보 원문을 하나도 읽지 못해 `assessment`가 `unknown`이면 코드가 추천을 `withheld`로 정하고 대상 ID를 비움.
- 제목은 앞뒤 공백 제거 후 1~100자. 범위를 벗어나면 모델 출력 오류로 처리함. 태그는 `db.normalize_tags()` 실행 후 20자를 넘는 항목을 버리고 앞에서 5개까지 남김.
- 관련 게시글의 ID·제목·점수는 도구 반환값을 사용함. 코드 검증 범위는 조회와 비교 대상의 일치 여부이며, 비교 내용의 정확성은 모델에 의존함.

### 10.9 응답 상태와 오류 처리

| status | 의미 |
|---|---|
| `ok` | 필수 도구가 성공하고 결과가 생성됨 |
| `partial` | 일부 도구가 실패했으나 결과는 생성됨 |
| `failed` | 결과 생성에 실패함. 그때까지의 도구 호출 기록은 보존 |
| `needs_input` | 실행에 필요한 정보가 부족해 도구 호출 없이 종료 |
| `unsupported` | 지원 범위 밖의 요청 |

**duplicate_check 상황별 결과**

| 상황 | status | 최종 생성 | 결과 |
|---|---|---|---|
| 필수 도구 모두 성공 | `ok` | O | 통합 시나리오 6항목 |
| 검색 성공, 후보 0개 | `ok` | O | `assessment: not_found` |
| `detect_duplicate` 실패 | `failed` | X | 판단 반복과 추가 보완 호출을 종료. 그때까지 실행한 도구 기록은 보존 |
| 일부 상세 조회 실패 | `partial` | O | 읽은 게시글로 판단, 읽지 못한 후보 표시 |
| 후보 ≥1, 상세 조회 성공 0건 | `partial` | O | `assessment: unknown`, `recommendation: withheld` |
| `suggest_tags` 실패 | `partial` | O | `existing_tags: []`, 태그는 초안으로만 생성 |
| MCP 연결 실패, 분류·최종 생성 실패, 비교 결과 검증 실패 | `failed` | — | `result: null` |

모델이 후보 일부만 골라 읽고 도구 실패가 없으면 `ok`로 처리함. 도구가 실패했지만 결과를 반환할 때 `partial`을 사용함.

처리한 실패를 포함한 실행 결과는 200으로 반환함. 입력 검증 실패는 422, 예상하지 못한 예외는 500. `/api/rag/ask`는 502·503으로 오류를 구분하고 Agent는 실패 전까지의 도구 호출 기록과 상태를 같은 응답에 담음. [ADR-0004](./adr/0004-agent-returns-failures-as-run-records.md)

**오류 메시지 정제**

| 오류 | 사용자 응답 | `logs/agent.log` | 콘솔 |
|---|---|---|---|
| MCP `is_error` (ToolError, 입력 검증) | 도구 메시지 그대로 | 오류 유형과 메시지 | 같음 |
| `rag.answer()` 예외, Gemini 호출·출력 오류 | 고정 문구 (§8.11 문구 재사용) | 오류 유형 | 원인. 출력 오류는 원본 응답 포함 |
| MCP 연결 실패 | "게시판 Tool에 연결하지 못했습니다." | 오류 유형 | traceback |
| 그 밖의 예외 | "처리 중 오류가 발생했습니다." (500) | 오류 유형 | traceback |

MCP 서버의 예상하지 못한 예외는 SDK가 공통 오류 메시지로 바꿔 전달함. 예외의 호출 스택은 자식 프로세스의 stderr에서 확인함. (§9.10)

### 10.10 POST /api/agent/run

**요청 예시**

```json
{"type": "duplicate_check", "draft": {"title": "", "body": "프로세스와 스레드의 문맥 교환 비용이 궁금합니다."}}
```

```json
{"type": "summarize", "post_id": 34}
```

```json
{"message": "#34 게시글 댓글 흐름 정리해 줘"}
```

| 요청 방식 | 필드 | 422 조건 |
|---|---|---|
| 유형 지정 | `type` = `duplicate_check` 또는 `writing_help` + `draft` | `draft` 누락 또는 `post_id`·`message` 지정 |
| 유형 지정 | `type` = `summarize` + `post_id` | `post_id` 누락 또는 `draft`·`message` 지정 |
| 자유 입력 | `message` | `message` 누락 또는 `draft`·`post_id` 지정 |

| 필드 | 검증 |
|---|---|
| `draft.title` | 앞뒤 공백 제거 후 0~100자. 생략 시 `""` |
| `draft.body` | 앞뒤 공백 제거 후 1~5,000자 |
| `post_id` | 1 이상 정수 |
| `message` | 앞뒤 공백 제거 후 1~500자 |

`question`은 자유 입력을 분류한 결과로 실행함. 유형 분류 없이 질문만 보내는 경로는 `/api/rag/ask`.

**요약 응답 예시**

```json
{
  "run_id": "a42f9c01",
  "type": "summarize",
  "type_source": "ui",
  "status": "ok",
  "result": {
    "post": {"id": 34, "title": "문맥 교환(context switch) 때 실제로 저장되는 것들"},
    "summary": "같은 프로세스의 스레드는 주소 공간을 공유해 문맥 교환 비용이 낮음.",
    "comment_count": 3
  },
  "message": null,
  "tools": [
    {"name": "get_post", "kind": "mcp", "by": "agent_code", "args": {"post_id": 34}, "outcome": "ok", "error": null}
  ]
}
```

| 필드 | 의미 | null인 경우 |
|---|---|---|
| `run_id` | 실행 ID. 로그와 연결 | — |
| `type` | 요청 유형 | 분류 실패, `unsupported` |
| `type_source` | `ui` 또는 `llm` | — |
| `result` | 유형별 결과 | `failed`, `needs_input`, `unsupported` |
| `message` | 사용자 안내 문구 | `ok` |
| `tools` | 실행 순서대로 정리한 도구 호출 기록 | — |
| `tools[].kind` | `mcp` 또는 `rag` | — |
| `tools[].by` | `model`(모델이 요청) 또는 `agent_code`(코드가 실행) | — |
| `tools[].args` | `post_id` 같은 호출 인자 | 초안을 받는 도구와 `rag.answer`, 인자가 없거나 확인되지 않은 거부 호출 |
| `tools[].outcome` | `ok`, `error`, `rejected` | — |
| `tools[].error` | 실패·거부 이유 | `outcome`이 `ok` |

**유형별 `result`**

```jsonc
// duplicate_check
{
  "assessment": "likely | partial | not_found | unknown",
  "related_posts": [{"id": 34, "title": "...", "score": 0.789,
                     "read_status": "read | failed | not_read",
                     "same_core_question": "yes | partly | no | null", "evidence": "... | null"}],
  "recommendation": "comment_on_existing | new_post | withheld",
  "target_post_id": 34,
  "recommendation_reason": "...",
  "suggested_title": "...",
  "suggested_tags": ["..."],
  "existing_tags": [{"name": "thread", "post_ids": [34, 3]}],
  "search_truncated": false
}
// summarize
{"post": {"id": 34, "title": "..."}, "summary": "...", "comment_count": 3}
// writing_help
{"suggested_title": "...", "suggested_tags": ["..."], "existing_tags": [{"name": "...", "post_ids": [1]}]}
// question: rag.answer() 반환값 그대로 (§5.6의 answer, insufficient_evidence, sources)
```

- `summarize`는 본문과 댓글을 함께 요약함. 댓글이 없으면 본문을 요약하고 댓글이 없음을 표시함.
- `writing_help`의 제목·태그는 §10.8의 길이와 태그 정규화 규칙으로 검증함.

### 10.11 실행 로그

| 항목 | 정책 |
|---|---|
| 저장 | `logs/agent.log`. `logging.FileHandler`, 콘솔에도 같은 내용 출력 |
| 형식 | `key=value` 한 줄. 모든 줄에 `run=<run_id>` |
| Git | `logs/`는 `.gitignore`에 추가 |
| 로그 파일 회전 | 미설정 |
| MCP 서버 로그 | 자식 프로세스의 stderr로 콘솔에만 출력. 파일에는 Agent 기록만 남김 |

| 시점 | 기록 |
|---|---|
| 시작 | 요청 유형, `type_source`, 입력 길이 |
| 도구 시도 | 단계, 도구 이름, `by`, 결과(`ok`, `error`, `rejected`), 대상 게시글 ID 또는 초안 길이, 오류 유형, 실행 시간 |
| LLM 호출 | 용도(분류, 판단 라운드, 최종 생성), 결과, 실행 시간 |
| 종료 | `status`, 종료 이유, 판단 라운드 수, 도구 실행 수, 모델 호출 수, 총 실행 시간 |

```text
INFO:     app.agent - run=a42f9c01 event=start type=duplicate_check source=ui title_chars=0 body_chars=59
INFO:     app.agent - run=a42f9c01 step=1 tool=detect_duplicate by=model outcome=ok results=5 620ms
INFO:     app.agent - run=a42f9c01 step=2 tool=get_post by=model post_id=34 outcome=ok 3ms
INFO:     app.agent - run=a42f9c01 event=end status=ok stop_reason=model_done rounds=4 tools=4 7120ms
```

로그 형식 예시. Agent가 기록하는 입력 요약에는 질문과 초안의 길이, 또는 게시글 번호만 남김. 예외 원인과 모델의 원본 오류 응답은 파일 로그에서 제외하고 콘솔에서 확인함. (§9.11)

### 10.12 화면 동작

| 화면 | 실행과 표시 |
|---|---|
| 작성 | `AI로 점검`으로 `duplicate_check` 실행. 중복 판단, 관련 글, 제목·태그와 `제목 적용`·`태그 적용` 버튼 표시 |
| 상세 | `AI 요약`으로 현재 게시글의 `summarize` 실행. 글 번호, 댓글 수, 요약 표시 |
| AI 도우미 | 자유 입력을 `/api/agent/run`으로 전송. 유형별 결과를 표시하고, `question`에는 답변과 참고 게시글 링크 제공 |

**작성 화면 규칙**

- AI 점검 버튼은 `type="button"`, 저장 버튼은 `button[type="submit"]`. 점검 버튼은 Agent 요청만 보내고, 글 저장은 저장 폼에서 실행함.
- 요청 중에는 제목·본문 입력란과 점검·저장 버튼을 비활성화하고 요청이 끝나면 복구함.
- 점검에 사용한 제목과 본문을 보관함. 사용자가 둘 중 하나를 바꾸면 점검 당시의 글과 다르다는 안내를 표시함. `제목 적용`은 보관한 값도 반영하며, 태그 수정은 점검 입력과 무관함.
- 제목이 비어 있어도 점검할 수 있음. 저장 시에는 제목이 필요함. (§5.7)
- 관련 글은 `post.html?id=` 링크로 표시하며, 원문 조회 여부는 `read_status` 값으로 확인함.

**공통**

- 결과 문장과 제목은 `textContent`로 표시함.
- 도구 호출 기록을 표시하고 `agent_code` 호출과 실패·거부 호출을 구분함.
- `partial`, `failed`, `needs_input`, `unsupported` 응답은 `message`를 화면에 표시함.

### 10.13 통합 시나리오

작성 중인 게시글을 점검하고 관련 글과 제안을 바탕으로 새 글이나 댓글 중 어느 방식으로 올릴지 정할 수 있어야 함.

<a href="./assets/integration-flow.png"><img src="./assets/integration-flow.png" alt="초안 점검에서 시작해 유사 게시글 검색, MCP 원문 조회, 중복 판단과 제안 표시, 저장 또는 기존 글 확인으로 이어지는 흐름" width="560"></a>

#### 입력 예시

```text
프로세스와 스레드 차이를 공부했는데
문맥 교환 비용이 아직 헷갈립니다.
이 질문을 게시판에 올려도 될까요?
```

#### 필수 출력

| 항목 | 표시 내용 | 응답 필드 |
|---|---|---|
| 중복 판단 | 핵심 질문 중복 여부 | `result.assessment`, `result.related_posts[].same_core_question` |
| 관련 게시글 | 검색 후보와 원문 조회 여부 | `result.related_posts` |
| 추천 행동 | 새 글 작성, 기존 글에 댓글 작성, 추천 보류 | `result.recommendation`, `result.target_post_id` |
| 추천 제목 | 새 글 제목 제안 | `result.suggested_title` |
| 추천 태그 | 새 글 태그 제안 | `result.suggested_tags` |
| 도구 호출 기록 | 실행 요청과 결과 | `tools` (응답 최상위) |

### 10.14 한계

- 같은 원문을 조회해도 실행마다 모델의 비교와 추천이 달라질 수 있음.
- 조회한 글이 비교 결과에서 빠지면 검증에 실패해 `failed`를 반환함. 발생 빈도는 실제 모델로 반복 실행해 확인할 항목.
- 검색에는 초안 앞 2,000자를 사용함. 뒤쪽에 있는 질문은 검색에 반영되지 않을 수 있음. (§9.12)
- `build_index` 재실행 전의 새 게시글·댓글은 후보에 나오지 않음. 상세 조회는 최신 원본을 읽음.
- 초안이 있는데도 모델이 `has_draft: false`로 분류할 수 있음.
- 동기 Gemini 호출이 실행 동안 작업 스레드를 점유함.
- 중복 점검에는 관측 기준 생성 호출 4~5회가 필요함. 검증 당시 무료 등급 한도인 분당 생성 요청 15회를 기준으로 분당 약 3회 점검 가능.

## 11. 검증과 완료 기준

### 11.1 테스트 환경

| 항목 | 방식 |
|---|---|
| 테스트 프레임워크 | pytest |
| API 테스트 | FastAPI TestClient |
| 테스트 DB | 테스트별 임시 SQLite 파일 |
| DB 파일 경로 변경 | monkeypatch |
| 스키마 생성 | TestClient Lifespan |

게시판 API 테스트는 테스트별 SQLite 파일에서 실제 SQL을 실행함.

SQLite의 `:memory:`는 연결마다 별도 데이터베이스를 생성하므로 요청별 연결 구조에는 사용하지 않음.

### 11.2 게시판

#### API

| 대상 | 검증 항목 |
|---|---|
| 목록 조회 | 빈 목록, 최신순 정렬, 태그, 댓글 개수 |
| 태그 필터 | 정상 검색, 정규화, 존재하지 않는 태그 |
| 상세 조회 | 본문, 댓글 정렬, 잘못된 ID |
| 게시글 작성 | 저장 결과, 태그 정규화, 서버 ID 및 작성일 부여 |
| 게시글 검증 | 빈 값, 길이 초과, 태그 개수 초과 |
| 댓글 작성 | 저장 결과, 존재하지 않는 게시글 |
| 댓글 검증 | 빈 본문 |

HTTP 상태 코드와 응답 JSON을 확인해 라우트, 입력 검증, DB 함수, SQL을 함께 검증함.

#### 브라우저

| 대상 | 기대 동작 |
|---|---|
| 목록 | 제목, 작성자, 태그, 작성일 표시 |
| 상세 | 본문 및 댓글 표시 |
| 화면 이동 | 제목 클릭 시 상세 화면으로 이동 |
| 댓글 작성 | 상세 화면에 즉시 반영 |
| 게시글 작성 | 새 게시글 상세 화면으로 이동 |
| 목록 갱신 | 새 게시글이 최상단에 표시 |
| XSS 방지 | 입력된 HTML 스크립트가 실행되지 않음 |

### 11.3 RAG

RAG 완료 기준과 인덱스·질의응답 자동 테스트 범위.

| 대상 | 기대 동작 |
|---|---|
| LLM API | 정상적인 질문에 답변 반환 |
| 문서 변환 | 제목, 본문, 태그, 댓글 포함 |
| 청크 분할 | 긴 본문 분할 |
| 임베딩 | 각 청크의 벡터 생성 |
| 검색 | 질문과 관련된 청크 검색 |
| Top-k | 유사도가 높은 결과 반환 |
| 생성 | 검색된 참고 자료 기반 답변 |
| 참고 게시글 | 참고 게시글 ID 및 제목 표시 |
| 근거 부족 | 관련 게시글이 부족하면 근거 부족 명시 |

RAG 인덱스 테스트(`tests/test_rag.py`)는 실제 Gemini API를 호출하지 않음. `llm.get_client()`만 가짜 클라이언트로 바꾸므로 응답 파싱, 벡터 검증, 정규화, 저장은 실제 코드로 실행됨.

| 대상 | 검증 항목 |
|---|---|
| RAG 문서 | 제목·태그·본문·댓글 포함, 작성자 제외, 빈 항목 생략 |
| 청크 분할 | 짧은 문서 1개, 긴 문서 분할·겹침·제목 머리줄, 끝 도달 시 종료 |
| 인덱스 생성 | 게시글 연결, `chunk_index`, 768차원, 길이 1, 모델 정보, 용도 설정 |
| 요청당 입력 | 청크 최대 20개 |
| 재생성 | 기존 인덱스 교체, 임베딩 최종 실패 시 기존 인덱스 유지 |
| 벡터 검증 | 차원 불일치, 길이 0 벡터 거부 |

| 항목 | 현재 자동 테스트 범위 |
|---|---|
| DB INSERT 실패 시 롤백 | DB 교체 전 임베딩이 실패하는 경우를 검증함. INSERT 실패는 추가 검증 후보로 남김 |
| NaN·Infinity 거부 | 응답 검증 코드에 포함함. 해당 입력을 쓰는 자동 테스트는 추가 검증 후보 |
| SDK 내부 재시도 | 재시도 이후 최종 실패만 재현함 |

질의응답 테스트(`tests/test_rag_ask.py`, 23개)는 `llm.get_client()`를 테스트용 클라이언트로 교체함. 검색 순위는 방향이 다른 벡터로 확인하고, 생성 응답은 JSON 문자열을 반환하도록 설정함.

| 대상 | 검증 항목 |
|---|---|
| 검색 | 점수 계산과 내림차순, 최대 k개, 청크와 게시글 연결, `RETRIEVAL_QUERY` 사용 |
| 인덱스 검증 | 빈 인덱스, 모델·차원 불일치 시 503 |
| 기준값 | 기준 미만 청크 제거, 남는 청크가 없으면 생성 호출 생략 |
| 참고 자료 | 선택한 청크와 질문이 생성 요청에 포함 |
| 출력 검증 | 빈 응답, JSON 파싱 실패, 스키마 검증 실패 시 502 |
| 참고 게시글 | 참고 자료 밖 ID 일부 제거, 전부 참고 자료 밖이면 502, 중복 ID 제거, 제목은 DB 값 |
| 응답 조합 | 충분한 근거, 부분 근거, 근거 부족, 모순 조합(참고 게시글 없음 + `false`) 502 |
| 호출 실패 | 임베딩·생성 최종 실패 시 502 |
| API 입력 | 빈 질문, 공백, 500자 초과 시 422 |

실제 모델의 JSON 응답과 검색 품질은 기본 데이터와 실제 Gemini API로 확인함. 아래 표는 Day 3 질의응답 전용 화면의 headless Chrome 검증 기록. 현재 Agent 화면 검증은 §11.6에 기록함.

| 대상 | 당시 확인 결과 |
|---|---|
| 헤더 | 4개 화면 모두 AI 도우미 링크 제공, 현재 화면 표시 |
| 요청 중 | `답변 생성 중…` 표시와 버튼 잠금 후 복구 |
| 충분한 근거 | 답변과 참고 게시글 번호·제목 표시, 근거 부족 안내 숨김 |
| 참고 게시글 링크 | 해당 게시글 상세 화면으로 이동 |
| 근거 부족 | 안내와 고정 문구 표시, 참고 게시글 영역 숨김 |
| 오류 | 공백 질문에 422 `detail` 표시, 입력 유지 |
| 모바일 폭 390px | 화면 가로 넘침 없음 |

### 11.4 MCP

| 대상 | 기대 동작 |
|---|---|
| 도구 실행 | 최소 3개의 도구 정상 동작 |
| 입력 검증 | 잘못된 입력값 거부 |
| 오류 응답 | 도구 실패 시 오류 반환 |
| 로그 | 도구 호출 내역 확인 가능 |

MCP 테스트(`tests/test_mcp.py`, 28개)는 같은 프로세스의 `Client(server)`에서 MCP 메시지로 도구를 호출함. DB는 임시 SQLite, Gemini 클라이언트는 방향이 다른 벡터를 반환하는 테스트용 객체를 사용함.

| 대상 | 검증 항목 |
|---|---|
| 도구 목록 | 3개 도구의 이름, 입력 스키마(제약 포함), 출력 스키마 |
| `get_post` | 원본 게시글·태그·댓글, 없는 ID `ToolError`, 0 이하 ID 거부, Gemini 호출 없음 |
| 초안 입력 | 빈 `body`·공백만 있는 `body`·길이 초과 거부, `title` 생략 허용 |
| 검색용 텍스트 | 제목 줄 생략, 2,000자 자르기와 `search_truncated` |
| `detect_duplicate` | 게시글별 최고 점수, 같은 게시글 한 번만, 0.60 미만 제외·0.60 포함, 최대 5개, 반올림, 빈 결과 |
| `suggest_tags` | 상위 게시글 최대 3개, 점수 합 정렬, 게시글 하나는 태그에 한 번만, 동점 시 처음 나온 순서, 최대 5개, `post_ids`, 태그 없는 게시글, 빈 결과 |
| 오류 | 빈 인덱스·모델 불일치, 임베딩 최종 실패 시 `ToolError` |
| `rag.search(k=None)` | 전체 청크를 점수 내림차순으로 반환, 기본 k=3 유지 |
| 당시 회귀 검증 | MCP 도입 전 테스트 55개 |

`scripts/check_mcp.py`로 실제 stdio 자식 프로세스, `.env` 설정, 프로세스 종료를 검증함. 프로토콜 `2026-07-28`로 연결됐으며 도구 3개와 실패 경로 2개(없는 ID, 공백 본문)의 응답을 확인함. 서버 로그는 stderr에만 출력됐음. 자동 테스트에서는 실제 DB를 초기화하는 `scripts.seed`를 사용하지 않음. [단독 실행 결과](../README.md#mcp-단독-실행-결과)

### 11.5 Agent

| 대상 | 기대 동작 |
|---|---|
| 요청 분류 | 최소 4가지 요청 유형 처리 |
| 도구 선택 | 요청에 필요한 도구 선택 |
| 도구 실행 | RAG 또는 MCP 도구 최소 1회 호출 |
| 반복 상한 | 최대 반복 횟수 초과 방지 |
| 반복 방지 | 동일 도구 무한 반복 방지 |
| 실패 처리 | 실패 이유를 최종 응답에 반영 |
| 도구 호출 기록 | 사용한 도구 목록 표시 |
| 실행 로그 | Agent 실행 과정 확인 가능 |

Agent 테스트(`tests/test_agent.py`, 56개)는 Gemini 클라이언트가 정해진 호출 요청과 최종 응답을 반환하게 함. MCP는 같은 프로세스의 `Client(server)`, DB는 임시 SQLite를 사용함. 모델 출력이 달라져도 도구 호출 정책을 일정하게 검증하기 위한 구성.

| 대상 | 검증 항목 |
|---|---|
| 요청 검증 | 필드 조합별 422, `message` 길이 |
| 유형 결정 | 버튼 유형은 분류 호출 없음, 자유 입력 분류 분기, `unsupported`, `has_draft: false`의 `needs_input` |
| 게시글 ID | 인정 패턴, 식별자가 아닌 숫자, 0개·2개 이상의 `needs_input` |
| 단순 경로 | `question`이 `rag.answer()` 결과를 그대로 담음, `summarize` 댓글 0개에서도 본문 요약, `writing_help` 제목·태그 검증 |
| Function Calling | 여러 호출 순차 처리, Function Response의 개수와 순서 일치 |
| 거부 | 같은 호출 키, 후보 밖 ID, 검색 전 `get_post` |
| 상한 | 라운드 6회 도달 시 종료, 도구 실행 상한 |
| 보완 호출 | 빠진 필수 호출을 `agent_code`로 실행, 조회 성공 0건일 때 다음 후보 조회 |
| 상태 정책 | §10.9 표의 모든 행 (후보 없음, 검색 실패, 일부·전체 조회 실패, `suggest_tags` 실패, 연결 실패) |
| 판단 검증 | 판정 값 계산, 비교 결과 누락·중복·미조회 ID, 잘못된 추천 대상, `unknown`의 `withheld`, `search_truncated` 전달 |
| 호출 기록·로그 | 실제 실행 기록과 `tools` 일치, `logs/agent.log`에 `run_id`별 기록, 원문 미기록, 오류 메시지 정제 |
| 저장 분리 | Agent 실행 후 게시글·댓글 수 변화 없음 |
| 회귀 | 기존 테스트 전체, `/api/rag/ask` |

`scripts/check_agent.py`에서 실제 stdio MCP 서버와 Gemini API에 연결할 때 사용한 입력.

| # | 유형 | 입력 |
|---:|---|---|
| 1 | `question` | 문맥 교환 비용이 왜 스레드가 더 싸요? |
| 2 | `duplicate_check` | LMS 예시 입력 (§10.13) |
| 3 | `writing_help` | B+ Tree 리프 노드의 연결 구조와 범위 검색 성능이 궁금합니다. 제목과 태그 추천해 줘 |
| 4 | `summarize` | #34 게시글 댓글 흐름 정리해 줘 |
| 5 | `question` (근거 부족) | 서울 딸기 농장 비료 종류 알려줘 |
| 6 | `summarize` (입력 필요) | 이 글 댓글 요약해 줘 |

통합 시나리오 입력은 작성 화면과 같은 유형 지정 경로로 5회 반복해 중복 판단과 추천 행동의 분포를 관찰함.

**2026-12-16 실행 결과** · 기본 데이터, `gemini-3.5-flash-lite`

| # | 분류 | status | 사용한 도구 | 결과 |
|---:|---|---|---|---|
| 1 | `question` | ok | `rag.answer` | 참고 게시글 #34 |
| 2 | `duplicate_check` | ok | `detect_duplicate`, `suggest_tags`, `get_post`(#34), `get_post`(#3). 모두 모델 선택 | `likely`, #34에 댓글 추천 |
| 3 | `writing_help` | ok | `suggest_tags` | 제목과 태그 추천 |
| 4 | `summarize` | ok | `get_post`(#34) | 본문과 댓글 요약 |
| 5 | `question` | ok | `rag.answer` | 최고 점수 0.588, 생성 없이 근거 부족 |
| 6 | `summarize` | needs_input | 없음 | 게시글 ID 요청 |

- 첫 실행에서 3번은 `has_draft: false`로 판단돼 `needs_input`을 반환함. 분류 기준과 대비 예시를 추가한 뒤 8개 사례를 3회씩 실행해 24회 기대 유형으로 분류됨. 표의 3번 결과는 수정 후 브라우저에서 확인한 기록.
- 유형을 지정한 과제 예시 5회는 모두 `ok`, `likely`, `comment_on_existing`(#34). 매번 #34·#3 원문 확인, 판단 라운드 3회, 도구 4회, 생성 호출 4회, 10~17초.
- #3을 한 실행에서는 `no`, 다른 실행에서는 `partly`로 판단함. #34가 두 실행에서 모두 `yes`여서 최종 판단은 `likely`로 같았음.
- 검증 당시 Gemini 무료 등급의 분당 생성 요청 15회 한도를 넘어 연속 실행 중 429가 발생함. 반복 실행 간격을 25초로 설정함.

### 11.6 통합 검증

| 대상 | 기대 동작 |
|---|---|
| AI로 점검 | 작성 화면에서 Agent 실행 |
| 검색 | 유사 게시글 검색 |
| MCP | 관련 게시글 상세 정보 조회 |
| AI 제안 | 중복 판단, 제목 및 태그 추천 |
| 참고 게시글 | 관련 게시글 및 사용한 도구 표시 |
| 게시글 작성 | AI 제안을 참고한 게시글 작성 |
| 저장 분리 | AI로 점검만으로는 게시글이 생기지 않음 |
| 오래된 결과 | 점검 후 제목·본문을 고치면 안내 표시, 제목 적용은 안내 없음 |
| AI 요약 | 상세 화면에서 현재 게시글 본문과 댓글 요약 |
| AI 도우미 | 네 가지 요청 유형별 결과와 `needs_input` 안내. 질문 답변에는 참고 게시글 링크 표시 |

실제 서버와 Gemini API에 연결한 headless Chrome으로 검증함. 저장 단계는 브라우저에서 `POST /api/posts`를 가로채 요청 데이터와 상세 화면 이동을 확인함. 실제 DB 쓰기는 게시판 저장 API 테스트에서 별도로 확인함.

| 대상 | 확인 결과 |
|---|---|
| AI로 점검 | LMS 예시 입력(제목 없음)으로 6항목 표시. 요청 중 제목·본문·두 버튼 잠금 후 복구 |
| 저장 분리 | AI 점검 전후 게시글 수 같음 |
| 제안 적용 | 제목·태그 입력란 반영, 제목 적용 후 오래된 결과 안내 없음 |
| 오래된 결과 | 점검 후 본문 수정 시 안내 표시 |
| 게시글 저장 요청 | 적용한 제목과 태그가 `POST /api/posts`에 담기고 응답 후 상세로 이동. 브라우저에서 실제 DB 저장은 생략 |
| AI 요약 | #34 본문과 댓글 3개 요약, `get_post`(#34) 표시 |
| AI 도우미 | 질문(참고 게시글 링크 #34), 제목·태그 추천, `needs_input` 안내 |
| 모바일 폭 (390px) | 점검 결과가 있는 작성 화면에서 가로 넘침 없음 |

### 11.7 과제 완료 기준

| 항목 | 완료 기준 |
|---|---|
| 애플리케이션 | 브라우저에서 실행 가능한 웹 애플리케이션 |
| 기본 데이터 | 데이터베이스에 게시글 30개 이상 |
| RAG | 필수 기능 구현 및 검증 |
| MCP | 최소 3개의 도구 구현 및 검증 |
| Agent | 최소 4가지 요청 유형 처리 |
| 통합 검증 | 웹 화면에서 통합 시나리오 시연 가능 |
| 테스트 | 테스트 질문 5개와 실행 결과 |
| 문서 | README에 구현 방식, 학습 내용, 한계점 기록 |

### 11.8 검증 명령

```bash
pytest
ruff check
ruff format --check
```

## 12. 설계 결정 기록

| ADR | 결정 |
|---|---|
| [ADR-0001](./adr/0001-post-comment-append-only.md) | 게시글과 댓글은 추가만 허용 |
| [ADR-0002](./adr/0002-tags-stored-as-strings-in-post-tags.md) | 태그 이름을 `post_tags`에 문자열로 저장 |
| [ADR-0003](./adr/0003-mcp-tools-delegate-generation-to-agent.md) | MCP는 조회·검색, Agent는 판단·생성 담당 |
| [ADR-0004](./adr/0004-agent-returns-failures-as-run-records.md) | Agent가 처리한 실패는 HTTP 200 실행 결과로 반환 |
