# AI Bulletin Board — PRD

> 크래프톤 정글 Week 16 · AI 게시판 도우미
>
> 관련 문서: [GLOSSARY](../GLOSSARY.md) · [ADR](./adr/)

## 구현 현황

| 단계 | 내용 | 상태 |
|---|---|---|
| Day 1 | 게시판 목록, 상세 조회, 글·댓글 작성, Tag Filter | 구현 완료 |
| Day 2 | Gemini API 연결 및 RAG Index 생성 | 구현 완료 |
| Day 3 | RAG 검색(Retrieval), 답변 생성(Generation), AI 도우미 화면 | 구현 완료 |
| Day 4 | MCP Server와 Tool 3개 (`get_post`, `detect_duplicate`, `suggest_tags`) | 구현 완료 |
| Day 5 | Agent 및 통합 시나리오 | 요구사항 정의 완료, 세부 설계 및 구현 예정 |

## 목차

1. [Project Overview](#1-project-overview)
2. [Tech Stack](#2-tech-stack)
3. [System Architecture](#3-system-architecture)
4. [Data Model](#4-data-model)
5. [API Specification](#5-api-specification)
6. [Frontend Specification](#6-frontend-specification)
7. [Seed Data](#7-seed-data)
8. [RAG Specification](#8-rag-specification)
9. [MCP Specification](#9-mcp-specification)
10. [Agent Specification](#10-agent-specification)
11. [Testing & Acceptance Criteria](#11-testing--acceptance-criteria)
12. [Architecture Decision Records](#12-architecture-decision-records)

## 1. Project Overview

### 1.1 목표

크래프톤 정글 학습 게시판을 구현하고, 게시판 데이터를 활용하는 AI 도우미 기능을 제공한다.

게시판 자체의 기능 확장이 아닌 AI 응용 기술의 원리 이해와 직접 구현을 목표로 한다.

| 기술 | 구현 목표 |
|---|---|
| RAG | 관련 Post를 검색하고 이를 근거로 답변 생성 |
| MCP | 게시판 기능을 AI가 호출할 수 있는 Tool로 제공 |
| Agent | 사용자 요청에 따라 필요한 Tool을 판단하고 실행 |

### 1.2 기능 범위

| 기능 | 세부 기능 |
|---|---|
| 게시판 | Post 목록, 상세 조회, 작성, Comment 작성, Tag Filter |
| AI 질의응답 | 게시판 데이터 기반 답변 및 출처 제공 |
| AI 요약 | Post 본문 및 Comment 요약 |
| AI 글쓰기 보조 | 중복 확인, 제목 추천, Tag 추천 |
| MCP | 게시판 기능을 Tool로 제공 |
| Agent | 요청 분석, Tool 선택 및 실행, 최종 응답 생성 |

### 1.3 제외 범위

| 기능 | 제외 이유 |
|---|---|
| Post·Comment 수정 및 삭제 | RAG Index 동기화 복잡도 감소 |
| 회원가입 및 로그인 | Author는 임의 문자열로 충분 |
| Pagination | 수십 개 규모의 Post |
| 키워드 검색 UI | 통합 시나리오에 필요하지 않음. `search_posts` Tool도 구현하지 않음 (§9.3) |
| 생성형 MCP Tool (`summarize_thread`, `create_post_draft`) | 생성은 Agent가 담당 ([ADR-0003](./adr/0003-mcp-tools-delegate-generation-to-agent.md)) |
| ORM 및 추가 Service Layer | 현재 규모에서 불필요한 추상화 |

---

## 2. Tech Stack

### 2.1 Application

| 영역 | 기술 |
|---|---|
| Language | Python 3.14 |
| Backend | FastAPI |
| Frontend | HTML, CSS, JavaScript, Fetch |
| Database | SQLite (`sqlite3`) |
| LLM | Gemini API (`google-genai`) |
| Embedding | Gemini API (`google-genai`) |
| Vector Search | NumPy |
| MCP | MCP Python SDK v2 (`mcp==2.3.0`), stdio |
| Agent | Python 직접 구현 |

### 2.2 Development

| 영역 | 기술 |
|---|---|
| Package Management | venv, pip, requirements.txt |
| Environment Variables | python-dotenv |
| Testing | pytest, FastAPI TestClient |
| HTTP Test Client | httpx2 |
| Linting / Formatting | Ruff |
| CI | GitHub Actions (도입 여부 미확정) |

### 2.3 구현 원칙

- 기존 웹 개발 지식을 활용하고 새로운 웹 프레임워크 학습을 최소화한다.
- Backend는 동기 `def`를 기본으로 사용하고 필요한 경우에만 비동기를 사용한다.
- Database는 ORM 없이 SQL을 직접 작성한다.
- Frontend는 화면별 HTML과 JavaScript 파일을 사용하는 MPA 구조로 구현한다.
- Vector Similarity와 Top-k 검색은 NumPy를 이용해 직접 구현한다.
- Agent는 별도 Agent Framework 없이 직접 구현한다.

### 2.4 개발 환경 및 Dependency

- 개발 환경: Python 3.14.10 / Windows
- 패키지 버전은 `requirements.txt`에 `==`로 고정한다.
- 실제 사용하는 Dependency만 추가한다.
- FastAPI TestClient에는 `httpx2`를 사용한다.
- MCP SDK v2의 서버 클래스는 `MCPServer`를 기준으로 한다. `mcp==2.3.0`은 기존 Dependency와 함께 설치해 `pip check` 충돌이 없음을 확인했다.

---

## 3. System Architecture

### 3.1 전체 구조

Day 2까지 구현한 게시판과 RAG Index 생성 경로다.

```mermaid
flowchart LR
    Browser["브라우저<br/>목록 · 상세 · 작성"] <-->|HTTP 요청 / JSON 응답| API["FastAPI<br/>app/main.py"]
    API --> DB["app/db.py"]
    Build["scripts/build_index.py"] --> RAG["app/rag.py"]
    RAG -->|Post 조회 · Chunk 교체| DB
    RAG -->|Chunk Embedding| LLM["app/llm.py"]
    LLM --> Gemini["Gemini API"]
    DB --> SQLite[("SQLite<br/>posts · comments · post_tags · chunks")]
```

FastAPI는 `db.py`의 `list_posts()`, `get_post()`, `create_post()`, `create_comment()`를 호출한다. RAG Index는 별도 스크립트에서 Post를 읽고 Gemini API로 Embedding을 만든 뒤 `replace_chunks()`로 `chunks`를 교체한다. Index 생성 및 갱신은 [§8.8](#88-rag-index-생성-및-갱신)을 참고한다.

Day 3에 추가한 질의응답 경로다.

```mermaid
flowchart LR
    Assistant["브라우저<br/>AI 도우미"] -->|POST /api/rag/ask| API["FastAPI<br/>app/main.py"]
    API -->|"rag.answer()"| RAG["app/rag.py<br/>search() · answer()"]
    RAG -->|Chunk · 제목 조회| DB["app/db.py"]
    RAG -->|질문 Embedding · 답변 생성| LLM["app/llm.py"]
    LLM --> Gemini["Gemini API"]
```

`rag.py`는 FastAPI에 의존하지 않는다. 오류는 예외로 알리고, `main.py`가 HTTP Status로 바꾼다.

Day 4에 추가할 MCP 경로는 §9.2를 참고한다. MCP Server는 FastAPI를 거치지 않고 `db.py`와 `rag.search()`를 직접 사용하며, `rag.py`의 예외는 `mcp_server.py`가 `ToolError`로 바꾼다.

### 3.2 Module Responsibilities

| 모듈 | 책임 |
|---|---|
| `app/main.py` | FastAPI 앱 생성, Routing, 요청 검증, 정적 파일 서빙 |
| `app/db.py` | DB 연결, SQL 실행, 데이터 접근, Tag 정규화 |
| `app/schema.sql` | Database Schema 정의 |
| `app/llm.py` | Gemini Client, 텍스트 생성, Embedding 생성 및 검증. Day 3: 구조화 출력 설정 추가 |
| `app/rag.py` | RAG Document 변환, Chunk 분할, RAG Index 생성. Day 3: 검색(`search()`), 답변 생성(`answer()`). Day 4: `search(k=None)` 전체 Chunk 반환 |
| `app/mcp_server.py` | Day 4: MCP Server, Tool 3개, 입력 검증, `ToolError` 변환, 호출 로그 |
| `app/static/` | Frontend 화면 및 API 호출 |
| `scripts/seed.py` | DB 초기화 및 Seed Data 적재 |
| `scripts/build_index.py` | RAG Index 전체 재생성 |
| `scripts/check_mcp.py` | 실제 stdio로 MCP Server를 실행해 Tool 목록과 호출 확인 |
| `scripts/check_llm.py` | Gemini 모델 ID 확인 및 생성 호출 확인 |
| `tests/` | 기능 및 동작 검증 |

### 3.3 데이터 접근 및 확장 구조

아래는 MCP Server를 추가할 때의 데이터 접근 구조다.

<a href="./assets/data-access.png"><img src="./assets/data-access.png" alt="Web API, RAG, MCP Server, Seed Script가 app/db.py 데이터 접근 함수를 공유한다. app/db.py가 SQLite에 접근한다." width="560"></a>

`db.py`는 FastAPI에 의존하지 않는다.

Web API, RAG Index 생성, Seed Script는 같은 데이터 접근 함수를 사용한다. Day 4의 MCP Server도 이 함수를 재사용하고, 별도 프로세스에서 stdio Transport로 실행한다(§9).

### 3.4 Request Flow

Post 작성 요청을 기준으로 한다.

<a href="./assets/post-request.png"><img src="./assets/post-request.png" alt="new.js의 POST /api/posts 요청을 FastAPI가 검증한다. db.create_post()가 게시글과 태그를 저장하고 커밋하면 FastAPI가 201과 저장된 게시글을 반환한다. new.js가 새 상세 화면으로 이동한다." width="560"></a>

### 3.5 Database Connection

| 항목 | 정책 |
|---|---|
| Connection Lifecycle | 요청마다 생성하고 응답 처리 후 종료 |
| Connection 공유 | 요청 간 공유하지 않음 |
| Thread 검사 | `check_same_thread=False` |
| Row Factory | `sqlite3.Row` |
| Foreign Key | 연결마다 `PRAGMA foreign_keys = ON` |
| SQL Parameter | `?` Placeholder와 Tuple 사용 |
| DB Path | `db.py`의 `DB_PATH` |
| Schema 초기화 | FastAPI Lifespan |
| Transaction | Post와 Tag 저장, RAG Index 교체를 각각 하나의 Transaction으로 처리 |

FastAPI의 동기 Dependency와 Route가 서로 다른 Thread에서 실행될 수 있으므로 `check_same_thread=False`를 사용한다.

Schema는 `CREATE TABLE IF NOT EXISTS`를 사용하여 서버 시작 시 반복 실행할 수 있도록 한다.

### 3.6 Project Structure

```text
w16-AI-bulletin/
├── app/
│   ├── __init__.py
│   ├── main.py          FastAPI와 게시판 API
│   ├── db.py            SQLite 연결과 데이터 접근
│   ├── llm.py           Gemini API 호출과 Embedding 검증·정규화
│   ├── rag.py           Document 변환, Chunk 분할, Index 생성
│   ├── mcp_server.py    MCP Server와 Tool
│   ├── schema.sql       게시판 및 RAG Index 테이블
│   └── static/
│       ├── index.html / index.js  목록
│       ├── post.html / post.js    상세
│       ├── new.html / new.js      작성
│       ├── assistant.html / assistant.js  AI 도우미
│       ├── common.js             공통 API 호출
│       └── style.css             공통 스타일
├── scripts/
│   ├── seed.py          Seed Data 적재
│   ├── check_llm.py     Gemini 모델 확인과 생성 테스트
│   ├── check_mcp.py     MCP stdio 호출 확인
│   └── build_index.py   RAG Index 전체 재생성
├── data/
│   ├── seed_posts.json  Seed Data 원본
│   └── bulletin.db      실행 시 생성
├── tests/
│   ├── conftest.py      게시판 API 테스트 설정
│   ├── test_api.py      게시판 API 테스트
│   ├── test_rag.py      RAG Index 테스트
│   ├── test_rag_ask.py  RAG 질의응답 테스트
│   └── test_mcp.py      MCP Tool 테스트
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

`bulletin.db`는 실행 시 생성하며 Git에서 제외한다.

---

## 4. Data Model

### 4.1 Entity Relationship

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

PK는 행을 식별하는 기본 키이고, FK는 다른 테이블의 행을 참조하는 외래 키다. Comment, Tag, Chunk의 `post_id`는 `posts.id`를 참조한다.

### 4.2 Database Schema

#### posts

| Field | Type | Constraint |
|---|---|---|
| id | INTEGER | PK, AUTOINCREMENT |
| title | TEXT | NOT NULL |
| body | TEXT | NOT NULL |
| author | TEXT | NOT NULL |
| created_at | TEXT | NOT NULL |

#### comments

| Field | Type | Constraint |
|---|---|---|
| id | INTEGER | PK, AUTOINCREMENT |
| post_id | INTEGER | FK → posts.id, NOT NULL |
| author | TEXT | NOT NULL |
| body | TEXT | NOT NULL |
| created_at | TEXT | NOT NULL |

#### post_tags

| Field | Type | Constraint |
|---|---|---|
| post_id | INTEGER | FK → posts.id, NOT NULL |
| name | TEXT | NOT NULL |

Composite Primary Key: `(post_id, name)`

#### chunks

RAG Index를 저장한다. `posts`와 1:N 관계다.

| Field | Type | Constraint |
|---|---|---|
| id | INTEGER | PK, AUTOINCREMENT |
| post_id | INTEGER | FK → posts.id, NOT NULL |
| chunk_index | INTEGER | NOT NULL, 0부터 시작 |
| text | TEXT | NOT NULL |
| embedding | BLOB | NOT NULL, 정규화한 float32 Vector |
| embed_model | TEXT | NOT NULL |
| dim | INTEGER | NOT NULL |

Unique: `(post_id, chunk_index)`

실제 SQL 정의는 [schema.sql](../app/schema.sql)을 기준으로 한다.

### 4.3 Data Rules

| 항목 | 규칙 |
|---|---|
| Post / Comment | Append-only. 수정 및 삭제 불가 |
| ID | Database에서 자동 부여하는 정수 |
| Author | 계정이 아닌 임의의 이름 문자열 |
| Tag | 소문자 문자열로 저장 |
| created_at | ISO 8601, 초 단위, 서버 로컬 시간, 시간대 표기 없음 |
| Referential Integrity | 존재하는 Post에만 Comment, Tag, Chunk 연결 가능 |

`created_at`은 서버에서 저장 시점에 결정한다. Seed Data는 원본 JSON에 기록된 날짜를 사용한다.

### 4.4 Tag Normalization

`db.normalize_tags()`에서 다음 규칙을 순서대로 적용한다.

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

Web API, Seed Script, MCP Tool, Agent에서 동일한 규칙을 적용한다.

---

## 5. API Specification

### 5.1 Endpoint Overview

| Method | Endpoint | 역할 | 성공 |
|---|---|---|---|
| GET | `/api/posts` | Post 목록 조회 | 200 |
| GET | `/api/posts/{id}` | Post 상세 조회 | 200 |
| POST | `/api/posts` | Post 작성 | 201 |
| POST | `/api/posts/{id}/comments` | Comment 작성 | 201 |
| POST | `/api/rag/ask` | RAG 질의응답 | 200 |
| POST | `/api/agent/run` | Agent 실행 | 미확정 |

`/api/rag/ask`는 §5.6에 정의한다. Agent Endpoint의 세부 Request와 Response 구조는 미확정이다.

### 5.2 GET /api/posts

Post 목록을 조회한다.

**Query Parameters**

| Parameter | Required | 역할 |
|---|---|---|
| tag | No | 특정 Tag가 붙은 Post만 조회 |

**Response**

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

**Rules**

- `created_at DESC`, `id DESC` 순으로 정렬한다.
- 목록에는 본문과 Comment 내용을 포함하지 않는다.
- Tag Filter에 동일한 Tag Normalization을 적용한다.
- 정규화한 Tag가 빈 값이면 전체 목록을 반환한다.
- 해당 Tag의 Post가 없으면 빈 배열을 반환한다.

### 5.3 GET /api/posts/{id}

Post 본문, Tag, Comment를 포함한 상세 정보를 조회한다.

**Response**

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

**Rules**

- Comment는 `created_at ASC`, `id ASC` 순으로 정렬한다.
- 존재하지 않는 Post ID는 404를 반환한다.

### 5.4 POST /api/posts

새 Post를 저장한다.

**Request**

```json
{
  "title": "제목",
  "body": "본문",
  "author": "작성자",
  "tags": ["rag", "embedding"]
}
```

**Response**

`GET /api/posts/{id}`와 동일한 형태를 반환한다. 새 Post의 `comments`는 빈 배열이다.

**Rules**

- Post와 Tag를 하나의 Transaction으로 저장한다.
- ID와 작성일은 서버에서 결정한다.
- 요청에 `id` 또는 `created_at`이 포함되어도 무시한다.

### 5.5 POST /api/posts/{id}/comments

특정 Post에 Comment를 추가한다.

**Request**

```json
{
  "author": "작성자",
  "body": "댓글 내용"
}
```

**Response**

```json
{
  "id": 80,
  "author": "작성자",
  "body": "댓글 내용",
  "created_at": "2026-12-11T10:00:00"
}
```

존재하지 않는 Post ID에 Comment를 작성하면 404를 반환한다.

### 5.6 POST /api/rag/ask

게시판 데이터를 근거로 질문에 답하고 Source(참고 게시글)를 반환한다. 처리 방식은 [§8.9](#89-retrieval)~[§8.11](#811-근거-부족-및-오류-처리)를 참고한다.

**Request**

```json
{
  "question": "문맥 교환 비용이 왜 스레드가 더 싼가요?"
}
```

**Response**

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

| Field | 의미 |
|---|---|
| `answer` | 답변 본문 |
| `insufficient_evidence` | 근거 부족 여부. 부분 근거도 `true` |
| `sources` | 답변이 근거로 사용한 Post의 ID와 제목. 제목은 DB 값을 사용한다 |

| 응답 유형 | `insufficient_evidence` | `sources` |
|---|---|---|
| 충분한 근거 | `false` | 1개 이상 |
| 부분 근거 | `true` | 1개 이상 |
| 근거 부족 | `true` | 빈 배열 |

**Rules**

- 근거 부족도 정상 응답(200)이다. 오류와 구분한다.
- Similarity Score와 Chunk 상세는 응답에 넣지 않고 서버 로그에 기록한다.

### 5.7 Input Validation

| Field | Validation |
|---|---|
| Post title | 1~100자 |
| Post body | 1~5,000자 |
| Comment body | 1~1,000자 |
| author | 1~30자 |
| tags | 정규화 후 0~5개 |
| Tag name | 1~20자 |
| RAG question | 1~500자 |

- 문자열의 앞뒤 공백을 제거한 후 검증한다.
- 공백만 있는 문자열은 거부한다.
- `tags`는 생략 가능하며 기본값은 빈 배열이다.
- Tag의 개수와 길이는 Normalization 이후에 검사한다.

### 5.8 Error Response

FastAPI 기본 오류 응답 형식을 사용한다.

| 상황 | Status |
|---|---|
| 존재하지 않는 Post 조회 | 404 |
| 존재하지 않는 Post에 Comment 작성 | 404 |
| 입력값 검증 실패 | 422 |
| 숫자가 아닌 Post ID | 422 |
| RAG Index가 비었거나 저장된 모델·차원이 현재 설정과 다름 | 503 |
| Gemini API 호출 최종 실패 (SDK 재시도 이후) | 502 |
| LLM 출력 오류 ([§8.11](#811-근거-부족-및-오류-처리)) | 502 |

RAG 오류의 `detail`은 문자열이다. 원인별 메시지는 §8.11을 따른다.

404 Response:

```json
{
  "detail": "게시글을 찾을 수 없습니다."
}
```

422는 FastAPI가 생성하는 `detail` 배열을 사용한다. 각 항목에는 `loc`, `msg` 등이 포함된다.

별도의 Error Response 형식이나 Exception Handler는 도입하지 않는다.

MCP Tool의 오류 응답은 §9.10에 정의한다. Agent의 오류 응답 방식은 별도로 정의한다.

---

## 6. Frontend Specification

### 6.1 Screen Overview

| 화면 | 파일 | 현재 구현 | 예정 |
|---|---|---|---|
| 목록 | `index.html`, `index.js` | Post 목록 및 Tag Filter | — |
| 상세 | `post.html`, `post.js` | 본문, Comment 조회 및 작성 | AI 요약 |
| 작성 | `new.html`, `new.js` | Post 작성 | AI로 점검 |
| AI 도우미 | `assistant.html`, `assistant.js` | RAG 질문, 답변, 근거 부족 안내, Source 표시 | — |

AI 요약 및 AI로 점검의 세부 UI와 동작 방식은 미확정이다.

### 6.2 Screen Layout

목록·상세·작성 화면은 Seed Data를 사용한 현재 구현 화면이다.

#### 목록 화면

<a href="./assets/screen-list.png"><img src="./assets/screen-list.png" alt="게시판 목록 화면. 전체 게시글 개수, 글쓰기 버튼, 게시글 제목과 태그, 작성자, 작성일, 댓글 개수가 보인다." width="480"></a>

- Tag 클릭 시 해당 Tag가 붙은 Post만 조회한다.
- 빈 목록 및 API 오류에 대한 안내를 표시한다.

#### 상세 화면

<a href="./assets/screen-detail.png"><img src="./assets/screen-detail.png" alt="게시글 상세 화면. 목록으로 돌아가는 링크, 제목과 본문, 태그, 댓글 목록과 작성 폼이 보인다." width="480"></a>

- Comment가 없으면 빈 목록을 숨긴다.
- AI 요약 결과 표시 방식은 미확정이다.

#### 작성 화면

<a href="./assets/screen-new.png"><img src="./assets/screen-new.png" alt="글쓰기 화면. 작성자, 제목, 본문과 쉼표로 구분하는 태그 입력란, 저장과 취소 버튼이 보인다." width="480"></a>

- Tag는 쉼표로 구분하여 입력한다.
- AI로 점검의 결과 표시 방식은 미확정이다.

#### AI 도우미 화면

<a href="./assets/ai-assistant.png"><img src="./assets/ai-assistant.png" alt="AI 도우미 화면 구성 예시. 질문 입력란, 질문하기 버튼, 답변, 참고 게시글 번호와 제목이 보인다." width="480"></a>

위 그림은 구성 예시다. 실제 동작은 다음과 같다.

- 모든 화면의 헤더에 "AI 도우미" 링크를 추가한다.
- 질문 입력란과 질문하기 버튼을 둔다. 요청 중에는 버튼을 비활성화한다.
- 답변 본문을 표시한다. `insufficient_evidence`가 `true`면 답변 위에 근거 부족 안내를 표시한다.
- Source마다 `#ID 제목`을 표시하고 `post.html?id=`로 연결한다.
- 오류가 나면 `detail`을 표시하고 입력한 질문을 유지한다.
- 답변과 제목은 `textContent`로 표시한다.

### 6.3 User Flow

<a href="./assets/user-flow.png"><img src="./assets/user-flow.png" alt="목록에서 제목을 누르면 상세로 이동하고 댓글을 작성하면 상세가 갱신된다. 글쓰기로 이동해 저장하면 새 게시글 상세가 열리며 목록으로 돌아갈 수 있다." width="560"></a>

### 6.4 Common Behavior

| 항목 | 구현 규칙 |
|---|---|
| API 호출 | `common.js`의 `api()` 재사용 |
| XSS 방지 | 사용자 입력은 `textContent`로 표시 |
| 줄바꿈 | `white-space: pre-wrap` |
| 작성일 | `YYYY-MM-DD HH:mm` 형식 |
| Comment 작성 후 | 상세 API 재호출 및 화면 갱신 |
| 중복 저장 방지 | 요청 중 Submit 버튼 비활성화 |
| 오류 처리 | 오류 메시지 표시 및 기존 입력 유지 |
| 입력 검증 | HTML `required`, `maxlength` 사용 |

FastAPI 오류 응답의 `detail`이 문자열이면 그대로 표시하고, 배열이면 각 항목의 `loc`과 `msg`를 표시한다.

Frontend와 API는 동일한 서버에서 제공하므로 별도의 CORS 설정은 사용하지 않는다.

### 6.5 Design System

| 항목 | 규칙 |
|---|---|
| CSS | Framework 없이 `style.css` 사용 |
| Font | Pretendard v1.3.9, 시스템 폰트 Fallback |
| Background | 미색 배경, 흰색 Card |
| Header | 둥근 형태 |
| Primary Button | 검정색 |
| Count Badge | 라임색 |
| Tag | 문자열별 고정 Pastel Color 6종 |
| Layout | 모바일 화면 대응 |

색상 및 간격은 CSS Variable로 관리한다.

AI 기능에서도 기존 `card`, `button`, `form`, `tag`, `badge` 등의 Class를 재사용한다.

동작하지 않는 버튼을 미리 배치하지 않는다.

---

## 7. Seed Data

### 7.1 Dataset

| 항목 | 내용 |
|---|---|
| 원본 | `data/seed_posts.json` |
| Post 수 | 36개 |
| Comment 수 | 총 90개, Post별 0~5개 |
| 언어 | 한국어 |
| Author | 형용사 + 동물 형태의 닉네임 12개 |
| 작성일 범위 | 2026-11-14 ~ 2026-12-11 |

### 7.2 Categories

| 주제 | Post 수 |
|---|---:|
| 정글 학습 Q&A | 9 |
| 알고리즘 스터디 | 9 |
| 운영체제 / 네트워크 | 9 |
| 프로젝트 회고 | 9 |
| 합계 | 36 |

### 7.3 JSON Structure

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

ID는 Database 적재 시 자동으로 부여한다.

### 7.4 Seeding Policy

<a href="./assets/seed-flow.png"><img src="./assets/seed-flow.png" alt="Seed Script가 JSON을 읽고 게시글을 작성일 순으로 정렬한다. 기존 테이블을 삭제하고 스키마를 재생성한 뒤 게시글과 댓글을 저장하고 개수를 출력한다." width="560"></a>

- Seed Script도 `db.py`의 기존 함수를 재사용한다.
- 서버 시작 시 자동으로 Seed Data를 적재하지 않는다.
- Database에는 최소 30개 이상의 Post가 존재해야 한다.
- AI 기능 검증 및 시연에 필요한 사례 데이터를 추가할 수 있다.

> Seed Script 실행 시 기존 Post와 Comment가 삭제되고 ID가 초기화된다.
> RAG Index(`chunks`)도 함께 삭제되므로 Seed 후에는 `python -m scripts.build_index`를 다시 실행한다.

---

## 8. RAG Specification

> LMS 필수 요구사항과 확정 기술을 정의한다. RAG Index 생성(Day 2)까지 구현했다. 검색과 답변 생성(Day 3, §8.9~8.11)까지 구현했다.

### 8.1 Objective

게시판 데이터를 검색하여 LLM 답변의 근거로 사용하고, 사용자에게 참고 Post를 제공한다.

### 8.2 Processing Flow

그림에서 Index 생성까지는 Day 2, 질문 Embedding, Chunk 검색, 답변 생성 및 참고 Post 표시는 Day 3에 구현했다.

<a href="./assets/rag-flow.png"><img src="./assets/rag-flow.png" alt="게시판 데이터를 Document와 Chunk로 변환하고 임베딩해 RAG Index를 만든다. 질문 임베딩을 인덱스와 비교해 Top-k Chunk를 검색한 뒤 질문과 Context를 LLM에 전달해 답변과 참고 Post를 생성한다." width="560"></a>

### 8.3 Functional Requirements

| 기능 | 요구사항 |
|---|---|
| LLM API | 외부 LLM 호출 및 응답 처리 |
| Document | 제목, 본문, Tag, Comment를 검색 대상에 포함 |
| Chunking | 긴 본문을 Chunk로 분할 |
| Embedding | 각 Chunk의 Embedding 생성 |
| Retrieval | 질문 Embedding과 Chunk Embedding 비교 |
| Top-k | 유사도가 높은 Chunk 검색 |
| Context | 검색 결과를 LLM 입력에 포함 |
| Citation | 참고 Post의 ID와 제목 표시 |
| Insufficient Evidence | 관련 Post가 부족하면 근거 부족을 명시 |

### 8.4 Technical Specification

| 항목 | 결정 |
|---|---|
| LLM Provider | Gemini API |
| Embedding Provider | Gemini API |
| SDK | google-genai |
| Vector Search | NumPy 직접 구현 |
| LLM Model ID | `gemini-3.5-flash-lite` (`.env`의 `GEMINI_CHAT_MODEL`) |
| Embedding Model ID | `gemini-embedding-001`, 768차원 (`.env`의 `GEMINI_EMBED_MODEL`) |
| RAG Document 구조 | 8.5 참고 |
| Metadata 구조 | `chunks.post_id`로 Post에 연결하고, 제목은 `posts`와 JOIN해 조회 |
| Chunk Size / Overlap | 500자 / 100자 (초기값, 8.6 참고) |
| Similarity Metric | Cosine Similarity. 질문과 Chunk의 Vector를 모두 정규화한 뒤 내적으로 계산한다 |
| Vector 저장 방식 | SQLite `chunks.embedding` BLOB (float32) |
| Index 갱신 정책 | 수동 전체 재생성 (8.8 참고) |
| Top-k | Chunk 3개 (8.9 참고) |
| 근거 부족 판단 기준 | Similarity Threshold 0.60 + LLM 판단 (8.10, 8.11 참고) |
| 답변 출력 형식 | Gemini Structured Output (JSON Schema) |

### 8.5 RAG Document

Post 하나를 RAG Document 하나로 변환한다. 항목 이름을 붙여 합친다.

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
| 제목, Tag, 본문, Comment 본문 | O | LMS 필수 변환 대상 |
| Post 작성자, 작성일 | X | 게시판의 기술 질문은 제목과 본문을 중심으로 검색한다. 날짜 기반 기능은 SQL로 처리한다 |
| Comment 작성자 | X | 이번 Seed의 닉네임은 기술 질문과 관련성이 낮아 댓글 본문만 넣는다. 댓글 흐름 분석은 원본 데이터를 조회하는 MCP Tool에서 다룰 예정이다 |

- Tag나 Comment가 없으면 해당 줄을 생략한다.

### 8.6 Chunking

| 항목 | 결정 |
|---|---|
| 방식 | 글자 수 기준 Sliding Window |
| Chunk Size | 500자 (제목 머리줄 제외) |
| Overlap | 100자 |
| 종료 조건 | 현재 Chunk의 끝이 Document 끝에 도달하면 종료 |
| 제목 머리줄 | 두 번째 이후 Chunk 앞에 `제목: ...` 줄 추가 |

```text
1,036자 Document
[0 ─────── 500)
          [400 ─────── 900)
                    [800 ──── 1036)   ← 끝에 도달, 종료
```

- 근거: Seed 기준 Document 길이는 192~1,036자이고 중간값은 329자다. 500자를 기준으로 하면 33개 Post는 Chunk 1개가 되고, 긴 회고 글 3개만 나뉜다. 1,000자로 하면 1개 글만 나뉘어 긴 본문 분할을 검증하기 어렵다.
- 종료 조건이 없으면 Overlap만으로 이루어진 Chunk가 추가로 생긴다.
- 제목 머리줄이 있으면 두 번째 이후 Chunk만 검색되어도 어느 Post의 내용인지 알 수 있다.
- 500 / 100은 초기값이다. Day 3 측정과 평가에서 긴 Post의 Chunk가 각각 상위에 검색되고 답변 근거로 쓰여 변경하지 않았다.
- 현재 Seed 결과: Post 36개 → Chunk 40개.

### 8.7 Embedding

| 항목 | 결정 |
|---|---|
| 함수 | `llm.embed(texts, task_type)` → `(n, 768)` 정규화 행렬 |
| Task Type | Chunk 저장 시 `RETRIEVAL_DOCUMENT`, 질문 검색 시(Day 3) `RETRIEVAL_QUERY` |
| Batch | 한 요청에 담는 최대 Chunk 수 20개 (Seed 기준 2회 호출) |
| 검증 | 형태가 `(n, 768)`인지, NaN·Infinity가 없는지, 길이 0인 Vector가 없는지 확인 |
| 정규화 | 길이를 1로 맞춘 뒤 저장 |
| 재시도 | SDK `HttpRetryOptions(attempts=4)`: 최초 1회 + 재시도 3회, 지수 백오프 |

- `gemini-embedding-001`은 3072보다 작은 차원으로 출력하면 직접 정규화해야 한다.
- Batch 20은 TPM을 보장하는 값이 아니다. TPM은 분당 누적 Token 수로 제한한다. 현재 규모에서는 Token 기반 분할을 구현하지 않는다.
- SDK 재시도는 기본으로 꺼져 있다. 직접 반복문을 작성하지 않고 SDK 설정으로 켠다. 이 설정은 같은 Client를 쓰는 텍스트 생성에도 적용된다.
- `gemini-embedding-001`을 유지하는 이유: `task_type`으로 문서와 질문을 명시적으로 구분할 수 있고, 정규화를 직접 구현하며 Cosine Similarity 원리를 확인할 수 있다. 여러 입력을 한 번에 Embedding하는 기능은 `gemini-embedding-2`도 지원하므로 선택 근거가 아니다.

### 8.8 RAG Index 생성 및 갱신

```text
python -m scripts.build_index

1. 모든 Post 조회 → RAG Document → Chunk     (메모리)
2. Embedding 생성 및 검증 (20개씩)           ← 실패 시 종료, 기존 Index 유지
3. 하나의 Transaction에서
   DELETE FROM chunks → INSERT 새 Chunk      ← 실패 시 Rollback, 기존 Index 유지
```

- 갱신 시점: 수동 전체 재생성. 새 Post·Comment 작성, Seed 재적재 후 실행한다.
- 새 Comment가 추가되면 해당 Post의 RAG Document가 바뀌므로 기존 Chunk는 재생성 전까지 이전 내용을 가진다.
- API 호출 중에는 DB 쓰기 Transaction을 열지 않는다.
- Post·Comment 작성 API에서 Index를 즉시 갱신하지 않는다(Day 3 결정). 즉시 갱신하면 게시판 저장이 Gemini 장애와 429의 영향을 받고, Comment 추가로 인한 재분할 처리도 필요하다. LMS와 통합 시나리오 모두 즉시 갱신을 요구하지 않는다.
- 따라서 새 Post·Comment는 재생성 전까지 검색되지 않는다. 이 제약은 README 한계점에 기록한다.

### 8.9 Retrieval

`rag.search(conn, question, k=3)`는 질문과 가까운 Chunk를 Score 순으로 최대 k개 반환한다. Threshold는 적용하지 않는다. `k=None`이면 전체 Chunk를 반환한다(Day 4, §9.8).

```text
질문
  │ llm.embed([질문], "RETRIEVAL_QUERY")  → q: (768,)
  ▼
chunks JOIN posts 전체 조회 → BLOB 복원 → M: (N, 768)
  │ 모델·차원 검증 (불일치 또는 빈 Index → 오류)
  ▼
scores = M @ q  → Score 내림차순 상위 k개
  ▼
[{post_id, title, chunk_index, text, score}, ...]
```

| 항목 | 결정 |
|---|---|
| k | 3. 측정에서 정답 Post가 2위인 질문이 있었고, 4~5위는 대부분 무관한 Chunk였다 |
| 같은 Post의 여러 Chunk | 제한하지 않는다. Chunk 단위로 고른다 |
| Index 검증 | Index가 비었거나 `embed_model`·`dim`이 현재 설정과 다르면 전체를 오류로 처리한다. 일부 Chunk만 제외하지 않는다 |
| Threshold 위치 | `search()`가 아니라 `answer()`에서 적용한다. Day 4 `detect_duplicate`·`suggest_tags`가 다른 기준으로 `search()`를 재사용한다 |
| 로그 | 질문 길이, 반환 Chunk 수, 상위 5개 Chunk와 Score. 질문 원문은 남기지 않는다(Day 4, §9.11) |

### 8.10 Answer Generation과 Citation

`rag.answer(conn, question)`는 검색, Threshold 적용, 생성, Citation 검증을 차례로 수행한다.

```text
search() 결과 (최대 3개)
  │ Score < 0.60인 Chunk 제거
  ├─ 남은 Chunk 없음 → 생성 호출 없이 근거 부족 응답 (고정 문구)
  ▼
Context 구성: Chunk마다 [Post ID, 제목] + Chunk 텍스트, 구분자로 감쌈
  ▼
llm 생성 호출 (System Instruction + 질문 + Context, JSON Schema 지정)
  ▼
{"answer", "source_ids", "insufficient_evidence"} 검증
  ▼
source_ids를 Context의 Post ID와 대조 → 제목은 DB 값 → 응답
```

**Similarity Threshold**

- 값은 0.60이다. 질문 10개로 정하고, 구현 후 질문 37개로 다시 검증해 유지했다.
- 일반적인 관련성 기준이 아니다. 아래 조건에서 측정한 경험적 기준이다. Embedding 모델, Task Type, Chunk 정책, Seed가 바뀌면 다시 측정한다.

| 질문 유형 (10개 측정) | 1위 Score |
|---|---|
| 관련 질문 5개 | 0.617 ~ 0.804 |
| 무관한 질문 4개 | 0.541 ~ 0.573 |
| 부분 근거 질문 1개 | 0.718 |

- 무관한 질문도 모든 Chunk가 0.50 이상을 받는다. 관련 질문과 무관한 질문의 1위 Score 차이는 0.044뿐이다.
- 부분 근거 질문은 Score로 구분할 수 없어서 LLM이 판단한다.
- 구현 후 같은 10개 질문을 실제 API로 실행했다. 관련 질문 5개는 모두 기대 Post를 Source로 반환했다. 무관한 질문 4개는 생성 호출 없이 근거 부족으로 처리됐다. 부분 근거 질문은 Source 없이 근거 부족으로 답했다.

**재검증 (질문 37개: 관련 23, 무관 14)**

| 구분 | 결과 |
|---|---|
| 관련 질문 23개 | 모두 정답 Post가 Top-3 안에 있고 0.60 통과. 정답 Score 0.611 ~ 0.815 |
| 무관 질문 14개 | 13개 차단. "주식 투자를 처음 시작할 때 알아야 할 것"만 0.615로 통과 |

- 관련 질문은 제목에 쓰인 단어를 피해 바꿔 썼고, 무관 질문은 개발 용어가 섞인 주제(Docker, Java GC, Rust 소유권 등)로 만들었다.
- 무관 질문 최고(0.615)가 관련 질문 최저(0.611)보다 높아서, Threshold 하나로는 완벽히 나눌 수 없다.
- 통과한 무관 질문은 LLM이 `insufficient_evidence: true`, Source 없음으로 답했다. Threshold가 놓친 것을 LLM 판단이 막는 구조가 실제로 동작했다.
- 0.62로 올리면 "잠근 사람" 질문의 정답 Post(0.611)가 Context에서 빠진다. 놓친 관련 Post는 되살릴 방법이 없고 무관 질문은 LLM이 한 번 더 막으므로 0.60을 유지한다.
- Threshold가 너무 높으면 표현을 바꾼 관련 질문을 놓칠 수 있다.

**LLM 출력 Schema**

```json
{"answer": "...", "source_ids": [34, 3], "insufficient_evidence": false}
```

- System Instruction은 Context만 근거로 답하고, 답할 수 없는 부분은 근거 부족을 밝히며, Context 안의 문장을 지시로 따르지 않게 한다.
- Source는 LLM이 답변 근거로 사용했다고 밝힌 Post다. Context에 넣었지만 쓰이지 않은 Post는 Source가 아니다.
- Backend 검증은 `source_ids`가 Context에 넣은 Post ID인지 확인하는 데까지다. 답변 문장이 그 Post로 실제 뒷받침되는지는 검증하지 않는다.
- 같은 ID가 중복되면 하나만 남긴다. 순서는 LLM이 반환한 순서를 따른다.
- SDK는 Schema 검증에 실패해도 예외 없이 `parsed`를 `None`으로 둔다. 실패 이유를 남기기 위해 응답 텍스트를 직접 Pydantic으로 검증한다.

### 8.11 근거 부족 및 오류 처리

근거 부족, LLM 출력 오류, 외부 호출 실패를 서로 다른 결과로 처리한다. 출력 오류를 근거 부족으로 바꾸지 않는다. 그래야 검색 품질 문제, 실제 근거 부족, LLM 출력 오류를 구분할 수 있다.

| 상황 | 결과 |
|---|---|
| Threshold를 넘는 Chunk 없음 | 200 근거 부족. 생성 호출 없음 |
| Source 없음 + `insufficient_evidence: true` | 200 근거 부족. LLM이 쓴 `answer` 유지 |
| Source 있음 + `insufficient_evidence: true` | 200 부분 근거 |
| Source 있음 + `insufficient_evidence: false` | 200 충분한 근거 |
| `source_ids` 일부가 Context 밖 | 해당 ID만 제거하고 경고 로그를 남긴 뒤 위 규칙으로 판정 |
| 빈 응답, JSON·Schema 검증 실패 | 502 LLM 출력 오류 |
| `source_ids`가 모두 Context 밖 | 502 LLM 출력 오류 |
| Source 없음 + `insufficient_evidence: false` | 502 LLM 출력 오류 |
| Gemini Embedding·생성 호출 최종 실패 | 502 호출 실패 |
| Index가 비었거나 모델·차원 불일치 | 503. `python -m scripts.build_index` 실행 안내 |

| 원인 | `detail` | 서버 로그 |
|---|---|---|
| Gemini 호출 실패 | "AI 서비스 호출에 실패했습니다." | 예외 메시지 |
| LLM 출력 오류 | "AI 응답을 처리하지 못했습니다." | 오류 유형과 원본 응답 텍스트 |

- 근거 부족 고정 문구: "게시판에서 이 질문에 답할 근거를 찾지 못했어요."
- 한계: 잘못된 ID를 제거해도 그 ID에 의존한 문장은 답변에 남을 수 있다. 의미 검증이나 추가 LLM 호출은 도입하지 않는다.

---

## 9. MCP Specification

> Day 4에 설계하고 구현했다. Tool 선정 원칙은 [ADR-0003](./adr/0003-mcp-tools-delegate-generation-to-agent.md)을 따른다.

### 9.1 Objective

게시판 기능을 AI가 호출할 수 있는 MCP Tool로 제공한다. Tool은 데이터 조회와 유사 Post 검색, 기존 Tag 집계를 맡고, 생성과 판단은 Day 5 Agent가 맡는다.

### 9.2 Architecture

<a href="./assets/mcp-architecture.png"><img src="./assets/mcp-architecture.png" alt="MCP Client와 별도 프로세스의 MCP Server가 stdio로 통신한다. 서버가 Tool을 선택하고 입력을 검증한 뒤 게시판 기능을 실행해 결과 또는 오류를 반환한다." width="560"></a>

```mermaid
flowchart LR
    Client["MCP Client<br/>scripts/check_mcp.py · tests · Day 5 Agent"] <-->|"stdio (JSON-RPC)"| Server["MCP Server<br/>app/mcp_server.py"]
    Server --> GetPost["get_post"]
    Server --> Dup["detect_duplicate"]
    Server --> Tags["suggest_tags"]
    Dup --> Helper["공통 검색 Helper<br/>검색용 텍스트 · rag.search(k=None) · Post별 최고 Score"]
    Tags --> Helper
    GetPost --> DB["app/db.py"]
    Tags -->|Tag 조회| DB
    Helper --> RAG["app/rag.py"]
    RAG --> DB
    RAG -->|질문 Embedding| LLM["app/llm.py → Gemini API"]
```

MCP Server는 FastAPI와 별도 프로세스로 실행하고, 같은 `db.py`·`rag.py`·`llm.py`를 import해서 각자 SQLite Connection을 연다. FastAPI의 HTTP API를 다시 호출하지 않는다.

### 9.3 Tool 선정

LMS 후보 6개 중 3개를 구현한다.

| Tool | 채택 | 이유 |
|---|:---:|---|
| `get_post` | O | 통합 시나리오의 "MCP Tool로 상세 정보 조회"에 직접 대응. DB 조회만 필요 |
| `detect_duplicate` | O | 통합 시나리오의 유사 Post 검색. Day 3 `rag.search()` 재사용 |
| `suggest_tags` | O | 글쓰기 보조와 통합 시나리오의 Tag 추천. 유사 Post의 기존 Tag 집계 |
| `summarize_thread` | X | Generation이 필요. 요약은 Agent가 `get_post` 결과로 생성 (ADR-0003) |
| `create_post_draft` | X | Generation이 필요. 개선 제목은 Agent가 생성 (ADR-0003) |
| `search_posts` | X | 통합 시나리오와 4가지 Agent 요청 유형에 필요하지 않음 |

| 판단 | 기준 | 담당 |
|---|---|---|
| Similarity | 의미가 가까운가 | `detect_duplicate` |
| Duplication | 핵심 질문이 같은가 | Agent |
| Recommendation | 새 Post를 쓸까, Comment를 달까 | Agent |

### 9.4 Functional Requirements

- 최소 3개의 Tool을 구현한다.
- Tool 입력값 검증을 수행한다.
- 실패 시 오류 응답을 반환한다.
- Tool 호출 로그를 기록한다.
- 테스트 코드, 로컬 Script 또는 Agent 호출로 요청과 응답을 검증할 수 있어야 한다.

### 9.5 Technical Specification

| 항목 | 결정 |
|---|---|
| SDK | MCP Python SDK `mcp==2.3.0`, `MCPServer` |
| Transport | stdio. Protocol 버전 `2026-07-28` 확인 |
| Execution | `python -m app.mcp_server`. FastAPI와 별도 프로세스 |
| Tool 함수 | 동기 `def`. SDK가 worker thread에서 실행한다 |
| DB Connection | Tool 호출마다 `db.connect()`로 열고 `try/finally`로 닫음 |
| Schema 초기화 | Server 시작 시 `db.init_schema()` 1회. Seed는 하지 않음 |
| Data Access | 기존 `db.py`, `rag.search()` 재사용 |
| Input Schema | Tool 함수 signature의 `Annotated` + Pydantic 제약. `main.py`는 import하지 않음 |
| Output | TypedDict 반환으로 Output Schema와 `structured_content` 생성. 목록은 이름 있는 객체로 감쌈 |
| Error Response | §9.10 |
| Logging | §9.11 |
| 검증 | in-process `Client(server)` 테스트 + `scripts/check_mcp.py`로 실제 stdio 확인 |

- SDK는 리스트를 그대로 반환하면 `{"result": [...]}`로 감싼다. 의미가 드러나도록 `{"candidates": [...]}`처럼 직접 이름을 붙인다.
- 입력 검증은 SDK가 Handler 실행 전에 수행한다. `"3"` 같은 문자열 숫자는 정수로 변환되고, 정의하지 않은 인자는 무시된다(설치 버전에서 확인).
- stdio Server에서는 stdout이 Protocol 통로다. Windows 환경에서 Tool 안의 `print()`가 Protocol stream에 섞여 Client가 Invalid JSON 오류를 기록하는 것을 확인했다. MCP Server 경로에서는 `print()`를 쓰지 않고 logging으로 stderr에만 출력한다.

### 9.6 Draft 입력과 검색용 텍스트

`detect_duplicate`와 `suggest_tags`는 Draft를 입력으로 받는다.

| Field | 필수 | 검증 |
|---|---|---|
| `title` | No | 앞뒤 공백 제거 후 0~100자. 생략 시 `""`. `null` 불허 |
| `body` | Yes | 앞뒤 공백 제거 후 1~5,000자 |

길이 제한은 §5.7의 Post 기준을 따르되, Draft는 저장 전 상태라 제목 생략을 허용한다.

검색용 텍스트는 RAG Document와 같은 형식으로 만들고 앞 2,000자만 사용한다. 원본 Draft는 자르지 않으며 Agent는 원본 전체를 판단에 쓴다.

```text
제목: 스레드의 문맥 교환        ← title이 비면 이 줄 생략
본문:
프로세스보다 스레드의 문맥 교환 비용이 왜 낮나요?
                ↓ 앞 2,000자
        rag.search(k=None)  (RETRIEVAL_QUERY)
```

- 형식을 맞춘 근거는 일관성이다. 검색 품질이 좋아진다고 검증한 것은 아니다.
- `gemini-embedding-001`의 입력 한도는 2,048 Token이다. 한국어 Seed 본문 5,000자는 2,897 Token으로 한도를 넘는다.
- 한도를 넘는 입력은 오류 없이 처리된다. 서로 다른 꼬리를 붙인 두 입력의 Embedding cosine이 한도 이내에서는 0.927, 한도 초과에서는 0.988이어서 한도 이후가 잘리는 것으로 판단한다. Gemini Developer API는 `auto_truncate=False`를 지원하지 않는다.
- 2,000자는 경험적 상한이다. 2,000자 기준 측정값은 영어 373, 코드 733, 한국어 1,180, 특수문자 1,214, 한·영·코드 혼합 1,303, 이모지 반복 1,779 Token이었다. 모든 입력에서 2,048 Token 미만을 보장하지는 않는다.
- 요청마다 `count_tokens`를 호출하지 않는다.

### 9.7 Tool 계약

#### get_post

| 항목 | 내용 |
|---|---|
| 입력 | `post_id: int` (1 이상) |
| 출력 | `db.get_post()` 결과. `GET /api/posts/{id}`와 같은 구조 |
| 실패 | 없는 ID: `ToolError("#999 게시글을 찾을 수 없습니다.")` |

```json
{
  "id": 34, "title": "문맥 교환(context switch) 때 실제로 저장되는 것들",
  "body": "...", "author": "...", "tags": ["context-switch", "process", "thread"],
  "created_at": "...",
  "comments": [{"id": 80, "author": "...", "body": "...", "created_at": "..."}]
}
```

원본 테이블을 읽으므로 RAG Index를 다시 만들지 않아도 새 Comment가 보인다. Gemini API를 호출하지 않는다.

#### detect_duplicate

Draft와 의미가 가까운 기존 Post(Similar Post) 후보를 반환한다. 중복 여부는 판정하지 않는다.

| 항목 | 내용 |
|---|---|
| 입력 | Draft (`title`, `body`) |
| 출력 | `candidates`: `{id, title, score}` 최대 5개, Score 내림차순. `search_truncated`: Tool이 2,000자로 잘랐는지 |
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

Tool description에 다음을 명시한다.

- `score`는 의미 유사도이며 중복 확률이 아니다.
- 중복 여부는 `get_post`로 원문과 Comment를 확인해서 판단한다.
- 빈 목록은 기준을 넘는 후보가 없다는 뜻이지 Duplicate Post가 없다는 보장이 아니다.

#### suggest_tags

Draft와 비슷한 기존 Post의 Tag를 모아 추천한다.

| 항목 | 내용 |
|---|---|
| 입력 | Draft (`title`, `body`) |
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

- 게시판에 없는 새 Tag는 추천하지 않는다. Agent가 보완한다.
- `post_ids`는 그 Tag를 가진 유사 Post이며 유사도 순서를 따른다. Score 합계는 정렬에만 쓰고 반환하지 않는다.

### 9.8 유사 Post 검색

두 검색 Tool은 공통 Helper로 검색하고, 후보 선별은 Tool별 상수로 따로 관리한다.

```text
Draft → 검색용 텍스트 (앞 2,000자)
  → rag.search(conn, text, k=None)     전체 Chunk, Score 내림차순
  → Post별 최고 Score                  같은 Post의 여러 Chunk는 한 번만
  ├─ detect_duplicate: Score ≥ 0.60, 상위 5개
  └─ suggest_tags:     Score ≥ 0.60, 상위 3개 → Tag 집계
  → 반올림(소수점 3자리)은 응답을 만들 때만
```

| 상수 (`mcp_server.py`) | 값 | 역할 |
|---|---:|---|
| `SEARCH_TEXT_MAX_CHARS` | 2000 | 검색용 텍스트 길이 상한 |
| `DUPLICATE_MIN_SCORE` | 0.60 | 유사 Post 후보의 최소 Score |
| `DUPLICATE_MAX_POSTS` | 5 | 유사 Post 후보 최대 개수 |
| `TAG_MIN_SCORE` | 0.60 | Tag 추천에 쓸 Post의 최소 Score |
| `TAG_SOURCE_POSTS` | 3 | Tag 추천에 쓸 Post 최대 개수 |
| `TAG_MAX` | 5 | 추천 Tag 최대 개수. §5.7 Tag 개수 제한과 같음 |

- `rag.MIN_SCORE`(0.60)를 재사용하지 않는다. 값은 같지만 Day 3은 답변 Context 선별, Day 4는 Agent가 검토할 후보 선별로 목적과 측정 근거가 다르다.
- Post별 최고 Score를 쓰는 이유: 긴 Post의 일부만 Draft와 같은 질문을 다뤄도 찾을 수 있다. 평균은 관련 없는 Chunk 때문에 Score가 깎이고, 합계는 Chunk가 많은 Post가 유리하다.
- 최고 Score도 Chunk가 많은 Post에 높은 Score가 나올 기회가 많다. 현재 Chunk가 2개 이상인 Post는 3개(#13, #27, #35)라 보정하지 않는다.
- Threshold는 무관한 Post를 걸러내는 용도다. 중복 판정 기준이 아니며, 관련 있지만 중복이 아닌 Post가 포함되는 것은 정상이다. Duplicate Post를 놓치지 않는 쪽을 우선한다.
- 두 Tool을 모두 호출하면 같은 Draft를 두 번 Embedding한다. Cache나 결과 전달은 도입하지 않는다.

**측정 (Draft 11개, 2026-12-14)**

실제 `rag.search()`를 썼고, 질문 Embedding만 batch 1회로 만들어 주입했다.

| Draft 유형 | 기대 Post 순위와 Score | 1위 Score | 0.60 이상 Post 수 |
|---|---|---:|---:|
| 다르게 쓴 중복 4개 (TCP, 뮤텍스, 메모리 누수, donation) | 모두 1위, 0.801 ~ 0.820 | 0.801 ~ 0.820 | 3 ~ 13 |
| LMS 예시 | #34 1위 0.789, #3 2위 0.741 | 0.789 | 27 |
| 같은 주제, 다른 질문 2개 | #34 1위 0.699 / #22 1위 0.686, #27 2위 0.665 | 0.686 ~ 0.699 | 6 ~ 7 |
| 무관 2개 (요리, Docker) | 없음 | 0.556 ~ 0.581 | 0 |
| 긴 Draft 2,465자, 질문이 앞 | #13 2위 0.792 | 0.795 | 36 |
| 긴 Draft 2,465자, 질문이 뒤 (잘림) | #13 12위 0.658 | 0.813 | 35 |

- 짧은 Draft 9개는 기대 Post가 모두 N=3, Score 0.60 안에 들었다. 가장 낮은 기대 Post Score는 0.665였다.
- 0.65로 올려도 기대 Post는 남지만 여유가 0.015라서 0.60을 쓴다. Day 3에서는 무관한 질문이 0.615를 받은 적이 있어 무관한 Post도 후보에 들 수 있다. 이런 후보는 Agent가 원문을 읽고 제외한다.
- N=5는 반환 데이터가 ID·제목·Score뿐이라 비용이 작고, 몇 개를 `get_post`로 읽을지는 Agent가 정한다.
- 중복 유형의 1위 Score가 같은 주제 유형보다 높았지만 표본이 작아 판정 기준으로 쓰지 않는다.
- 긴 Draft는 질문이 앞에 있어도 배경 설명이 Embedding을 지배했고, 거의 모든 Post가 0.60을 넘었다. 질문이 잘린 경우는 기대 Post를 놓쳤다. N을 늘려도 해결되지 않는다.

### 9.9 Tag 집계 (`suggest_tags`)

```text
상위 유사 Post 최대 3개 (Score 내림차순)
  → Post마다 Tag를 저장된 순서대로 꺼냄
  → Tag별로 그 Tag를 가진 Post의 Score를 더함 (Post 하나는 Tag 하나에 한 번만)
  → Score 합 내림차순 안정 정렬 (동점이면 처음 나온 순서)
  → 상위 5개 + 출처 Post ID
```

- Post Score 범위가 0.60~0.82로 좁아서 Score 합은 사실상 "등장한 Post 수가 먼저, 같으면 Post Score 순"으로 정렬된다. 측정 Draft에서는 빈도순과 결과가 같았다. Score 합을 고른 근거는 Post의 관련성도 반영할 수 있다는 설계상의 장점이다.
- `회고`처럼 장르를 나타내는 Tag가 여러 Post에서 나오면 상위에 올 수 있다(측정: 뮤텍스 Draft에서 2위). 회고 글에는 맞는 Tag일 수 있어 금지 목록은 두지 않는다. 출처 Post ID를 보고 Agent가 고른다.
- 측정에서 상위 Post를 5개 쓰면 장르 Tag가 더 많이 섞여 3개로 정했다.

### 9.10 오류 처리

예상한 실패는 `ToolError`로 알린다. Client는 `is_error=True`와 메시지를 받는다. SDK가 메시지 앞에 `Error executing tool <name>: `을 붙인다.

| 상황 | 결과 |
|---|---|
| 입력 형식·범위 위반 | SDK 입력 검증 오류 (`is_error=True`, Pydantic 메시지) |
| 없는 Post ID | `ToolError` "#N 게시글을 찾을 수 없습니다." |
| 유사 Post 또는 Tag 없음 | 정상 응답, 빈 목록 |
| `rag.IndexNotReadyError` | `ToolError` "{원인} python -m scripts.build_index로 Index를 다시 만들어 주세요." |
| `rag.LLMCallError` (Embedding 최종 실패, API Key 누락 포함) | `logger.exception()`으로 원인을 남긴 뒤 `ToolError` "AI 서비스 호출에 실패했습니다." |
| 그 밖의 예외 (`GEMINI_EMBED_MODEL` 누락, SQLite 오류 등) | SDK 기본 처리. Client는 "Error executing tool <name>"만 받고 traceback은 stderr |
| 없는 Tool 이름 | SDK가 `is_error=True` "Unknown tool" |

- 응답에 `ok`, `error_code` 같은 필드를 따로 두지 않는다. MCP 표준인 `is_error`를 쓴다.
- `GEMINI_EMBED_MODEL` 누락은 `rag.search()`에서 외부 호출 예외 처리 범위 밖에서 발생해 `LLMCallError`가 되지 않는다. 환경 변수 오류가 모두 같은 결과가 되는 것은 아니다.

### 9.11 Logging

모든 로그는 stderr로 출력한다.

| 출처 | 기록 |
|---|---|
| `mcp_server.py` | 정상 호출마다 한 줄. Tool 이름, 입력 요약(`post_id` 또는 Draft 길이), `search_truncated`, 결과 수, 실행 시간 |
| `rag.search()` | 질문 길이, 반환 Chunk 수, 상위 5개 Chunk와 Score |
| MCP SDK | 입력 검증 거부(필드 이름만), `ToolError` 실패, 예상하지 못한 예외의 traceback |

```text
INFO:     app.rag - 검색 query_chars=63 results=40 top=[#34-0 0.789, #3-0 0.741, #19-0 0.681, #22-0 0.679, #27-2 0.679]
INFO:     app.mcp_server - tool=detect_duplicate title_chars=0 body_chars=59 search_truncated=False results=5 outcome=ok 547ms
```

- 직접 남기는 로그에는 Draft와 질문 원문을 넣지 않고 길이만 넣는다. 이 정책은 Day 3 질의응답의 `rag.search()` 로그에도 적용된다.
- SDK가 남기는 오류 로그에 입력값이 포함될 가능성까지 막지는 않는다.
- 파일 저장은 하지 않는다. Agent 실행 로그 저장(LMS §9)은 Day 5에서 정한다.

### 9.12 한계

- 새 Post·Comment는 `build_index` 재실행 전까지 `detect_duplicate`, `suggest_tags`에서 검색되지 않는다. `get_post`는 바로 보인다.
- 검색용 텍스트 2,000자 이후의 내용은 검색에 반영되지 않는다. 긴 배경 설명은 핵심 질문을 희석한다.
- 같은 텍스트에 Gemini가 매번 같은 Vector를 돌려주는지는 확인하지 않았다. 결과는 같은 Query Vector와 같은 Index를 전제로 결정적이다.
- 0.60과 N=5, 3은 Draft 11개로 정한 경험적 초기값이다. Embedding 모델, Chunk 정책, Seed가 바뀌면 다시 측정한다.
- `suggest_tags`는 게시판에 없는 Tag를 추천하지 못하고, 장르 Tag가 섞일 수 있다.

---

## 10. Agent Specification

> LMS 필수 요구사항을 정의한다. 세부 판단 및 실행 로직은 미확정이다.

### 10.1 Objective

사용자의 자연어 요청을 이해하고 필요한 RAG 또는 MCP Tool을 선택하여 최종 결과를 생성한다.

### 10.2 Processing Flow

<a href="./assets/agent-flow.png"><img src="./assets/agent-flow.png" alt="Agent가 요청을 분류하고 필요한 작업을 판단한다. Tool을 실행해 결과를 확인하고 추가 작업이 필요하면 반복한다. 완료 또는 종료 조건 충족 시 최종 답변을 반환한다." width="560"></a>

### 10.3 Request Types

다음 요청 유형 중 최소 4가지를 지원한다.

| 요청 유형 | 예시 |
|---|---|
| 게시판 질문 답변 | 프로세스와 스레드의 차이를 설명한 글을 찾아줘 |
| 중복 Post 확인 | 이 질문을 새 글로 올려도 될까? |
| 글쓰기 보조 | 제목과 Tag를 추천해줘 |
| Comment 요약 | 이 Post의 댓글 흐름을 정리해줘 |
| 운영자 보조 | 논쟁이 심한 댓글이 있는지 봐줘 |
| 주간 리포트 | 이번 주 많이 나온 주제를 알려줘 |

### 10.4 Functional Requirements

| 기능 | 요구사항 |
|---|---|
| Request Classification | 사용자 요청 유형 분류 |
| Tool Selection | 필요한 RAG 또는 MCP Tool 선택 |
| Tool Execution | RAG 또는 MCP Tool 최소 1회 이상 호출 |
| Iteration Limit | 최대 반복 횟수 설정 |
| Loop Prevention | 동일 Tool 무한 반복 방지 |
| Failure Handling | Tool 실패 이유를 최종 답변에 반영 |
| Tool Trace | 최종 답변에 사용한 Tool 목록 표시 |
| Execution Log | Agent 실행 과정 기록 |

### 10.5 Technical Specification

| 항목 | 결정 |
|---|---|
| Implementation | Python 직접 구현 |
| Agent Framework | 사용하지 않음 |
| 지원 요청 유형 | 미확정 |
| 요청 분류 방식 | 미확정 |
| Tool 선택 방식 | 미확정 |
| 최대 반복 횟수 | 미확정 |
| 종료 조건 | 미확정 |
| 오류 처리 방식 | 미확정 |
| Logging | 미확정 |

Day 4 MCP 설계에서 Day 5로 넘긴 사항이다.

- 중복 여부 판단, 새 Post 또는 Comment 작성 추천, 요약, 개선 제목, 최종 Tag 선택은 Agent가 맡는다(ADR-0003).
- `detect_duplicate`의 빈 결과나 `search_truncated: true`를 "Duplicate Post 없음"으로 단정하지 않는다.
- 긴 Draft는 배경 설명이 Embedding을 희석하므로, Agent가 핵심 질문을 뽑아 Tool에 넘기는 방식을 검토한다.
- Agent가 MCP Server에 연결하는 방식(stdio subprocess 또는 in-process `Client(server)`)과 상세 화면 AI 요약 버튼의 호출 경로를 정한다.

### 10.6 Integration Scenario

사용자가 작성하려는 Post를 AI로 점검하고, 관련 정보를 바탕으로 작성 여부를 판단할 수 있어야 한다.

<a href="./assets/integration-flow.png"><img src="./assets/integration-flow.png" alt="작성 중 AI로 점검을 누르면 Agent가 유사 게시글을 검색하고 MCP Tool로 상세 내용을 조회한다. 사용자는 중복 판단과 AI 제안을 확인한 뒤 게시글을 저장할 수 있다." width="560"></a>

**Example Input**

```text
프로세스와 스레드 차이를 공부했는데
문맥 교환 비용이 아직 헷갈립니다.
이 질문을 게시판에 올려도 될까요?
```

**Required Output**

| 항목 | 내용 |
|---|---|
| Duplicate Assessment | 기존 Post와의 중복 가능성 |
| Related Posts | 관련 Post 목록 |
| Recommendation | 새 Post 또는 기존 Post의 Comment 작성 제안 |
| Suggested Title | 개선된 제목 |
| Suggested Tags | 추천 Tag |
| Tool Trace | 사용한 Tool 목록 |

---

## 11. Testing & Acceptance Criteria

### 11.1 Test Environment

| 항목 | 방식 |
|---|---|
| Test Framework | pytest |
| API Test | FastAPI TestClient |
| Test Database | 테스트별 임시 SQLite 파일 |
| DB Path 변경 | monkeypatch |
| Schema 생성 | TestClient Lifespan |

게시판 API 테스트는 내부 함수 Mock 없이 실제 Database 접근을 포함한다.

SQLite의 `:memory:`는 Connection마다 별도 Database를 생성하므로 요청별 Connection 구조에는 사용하지 않는다.

### 11.2 Bulletin Board

#### API

| 대상 | 검증 항목 |
|---|---|
| 목록 조회 | 빈 목록, 최신순 정렬, Tag, Comment 개수 |
| Tag Filter | 정상 검색, 정규화, 존재하지 않는 Tag |
| 상세 조회 | 본문, Comment 정렬, 잘못된 ID |
| Post 작성 | 저장 결과, Tag 정규화, 서버 ID 및 작성일 부여 |
| Post Validation | 빈 값, 길이 초과, Tag 개수 초과 |
| Comment 작성 | 저장 결과, 존재하지 않는 Post |
| Comment Validation | 빈 본문 |

HTTP Status와 Response JSON을 검증하여 Route, 입력 검증, DB 함수 및 SQL을 함께 테스트한다.

#### Browser

| 대상 | 기대 동작 |
|---|---|
| 목록 | 제목, Author, Tag, 작성일 표시 |
| 상세 | 본문 및 Comment 표시 |
| 화면 이동 | 제목 클릭 시 상세 화면으로 이동 |
| Comment 작성 | 상세 화면에 즉시 반영 |
| Post 작성 | 새 Post 상세 화면으로 이동 |
| 목록 갱신 | 새 Post가 최상단에 표시 |
| XSS 방지 | 입력된 HTML Script가 실행되지 않음 |

### 11.3 RAG

아래 표는 RAG 전체 완료 기준이다. Day 2에 작성한 자동 테스트의 범위는 그 아래에 정리했다.

| 대상 | 기대 동작 |
|---|---|
| LLM API | 정상적인 질문에 답변 반환 |
| Document 변환 | 제목, 본문, Tag, Comment 포함 |
| Chunking | 긴 본문 분할 |
| Embedding | 각 Chunk의 Vector 생성 |
| Retrieval | 질문과 관련된 Chunk 검색 |
| Top-k | 유사도가 높은 결과 반환 |
| Generation | 검색된 Context 기반 답변 |
| Citation | 참고 Post ID 및 제목 표시 |
| Insufficient Evidence | 관련 Post가 부족하면 근거 부족 명시 |

RAG Index 테스트(`tests/test_rag.py`)는 실제 Gemini API를 호출하지 않는다. `llm.get_client()`만 가짜 Client로 바꾸므로 응답 파싱, Vector 검증, 정규화, 저장은 실제 코드로 실행된다.

| 대상 | 검증 항목 |
|---|---|
| RAG Document | 제목·Tag·본문·Comment 포함, 작성자 제외, 빈 항목 생략 |
| Chunking | 짧은 Document 1개, 긴 Document 분할·Overlap·제목 머리줄, 끝 도달 시 종료 |
| Index 생성 | Post 연결, `chunk_index`, 768차원, 길이 1, 모델 정보, Task Type |
| Batch | 한 요청 최대 20개 |
| 재생성 | 기존 Index 교체, Embedding 최종 실패 시 기존 Index 유지 |
| Vector 검증 | 차원 불일치, 길이 0 Vector 거부 |

| 항목 | 현재 자동 테스트 범위 |
|---|---|
| DB INSERT 실패 시 Rollback | DB 교체 전 Embedding이 실패하는 경우를 검증한다. INSERT 실패는 추가 검증 후보로 남긴다 |
| NaN·Infinity 거부 | 응답 검증 코드에 포함돼 있다. 해당 입력을 쓰는 자동 테스트는 추가 검증 후보로 남긴다 |
| SDK 내부 재시도 | 재시도 이후 최종 실패만 재현한다 |

Day 3 질의응답 테스트(`tests/test_rag_ask.py`, 23개)다. Day 2와 같이 `llm.get_client()`만 가짜 Client로 바꾼다. 가짜 Embedding은 방향이 서로 다른 Vector를 반환해야 순위를 검증할 수 있다. 가짜 생성 응답은 JSON 문자열을 반환한다.

| 대상 | 검증 항목 |
|---|---|
| Retrieval | Score 계산과 내림차순, 최대 k개, Chunk와 Post 연결, `RETRIEVAL_QUERY` 사용 |
| Index 검증 | 빈 Index, 모델·차원 불일치 시 503 |
| Threshold | 기준 미만 Chunk 제거, 남는 Chunk가 없으면 생성 호출 생략 |
| Context | 선택한 Chunk와 질문이 생성 요청에 포함 |
| 출력 검증 | 빈 응답, JSON 파싱 실패, Schema 검증 실패 시 502 |
| Citation | Context 밖 ID 일부 제거, 전부 Context 밖이면 502, 중복 ID 제거, 제목은 DB 값 |
| 응답 조합 | 충분한 근거, 부분 근거, 근거 부족, 모순 조합(Source 없음 + `false`) 502 |
| 호출 실패 | Embedding·생성 최종 실패 시 502 |
| API 입력 | 빈 질문, 공백, 500자 초과 시 422 |

실제 Structured Output 호출과 검색 품질은 pytest가 아니라 실제 Gemini API로 수동 확인한다.

AI 도우미 화면은 실제 서버와 Gemini API에 연결한 headless Chrome에서 확인했다.

| 대상 | 확인 결과 |
|---|---|
| 헤더 | 4개 화면 모두 "AI 도우미" 링크, 현재 화면 표시 |
| 요청 중 | 버튼 비활성화, "답변 생성 중…" 표시 후 복구 |
| 충분한 근거 | 답변, 참고 게시글 `#ID 제목` 표시, 근거 부족 안내 숨김 |
| Source 링크 | 클릭 시 해당 Post 상세 화면으로 이동 |
| 근거 부족 | 노란 안내와 고정 문구, 참고 게시글 영역 숨김 |
| 오류 | 공백 질문 → 422 `detail` 표시, 입력한 질문 유지 |
| 모바일 폭 (390px) | 레이아웃 깨짐 없음 |

### 11.4 MCP

| 대상 | 기대 동작 |
|---|---|
| Tool Execution | 최소 3개의 Tool 정상 동작 |
| Input Validation | 잘못된 입력값 거부 |
| Error Response | Tool 실패 시 오류 반환 |
| Logging | Tool 호출 내역 확인 가능 |

Day 4 MCP 테스트(`tests/test_mcp.py`, 28개)다. `tests/test_mcp.py`는 in-process `Client(server)`로 실제 MCP 메시지를 주고받고, 기존처럼 임시 SQLite와 가짜 Gemini Client를 쓴다. 가짜 Embedding은 방향이 다른 Vector로 Score를 정해 둔다.

| 대상 | 검증 항목 |
|---|---|
| Tool 목록 | 3개 Tool의 이름, 입력 Schema(제약 포함), Output Schema |
| `get_post` | 원본 Post·Tag·Comment, 없는 ID `ToolError`, 0 이하 ID 거부, Gemini 호출 없음 |
| Draft 입력 | 빈 `body`·공백만 있는 `body`·길이 초과 거부, `title` 생략 허용 |
| 검색용 텍스트 | 제목 줄 생략, 2,000자 자르기와 `search_truncated` |
| `detect_duplicate` | Post별 최고 Score, 같은 Post 한 번만, 0.60 미만 제외·0.60 포함, 최대 5개, 반올림, 빈 결과 |
| `suggest_tags` | 상위 Post 최대 3개, Score 합 정렬, Post 하나는 Tag에 한 번만, 동점 시 처음 나온 순서, 최대 5개, `post_ids`, Tag 없는 Post, 빈 결과 |
| 오류 | 빈 Index·모델 불일치, Embedding 최종 실패 시 `ToolError` |
| `rag.search(k=None)` | 전체 Chunk를 Score 내림차순으로 반환, 기본 k=3 유지 |
| 회귀 | 기존 55개 테스트 |

실제 stdio 경로(subprocess, `.env` 로딩, 종료)는 `scripts/check_mcp.py`로 실제 DB와 Gemini API에 연결해 수동 확인했다. Protocol `2026-07-28`로 연결됐고, 3개 Tool과 실패 경로 2개(없는 ID, 공백 본문)가 기대대로 응답했으며 stdout 오염 없이 Server 로그가 stderr로 나왔다. 결과는 README에 기록했다. 자동 테스트에서 실제 DB를 초기화하는 `scripts.seed`는 쓰지 않는다.

### 11.5 Agent

| 대상 | 기대 동작 |
|---|---|
| Request Classification | 최소 4가지 요청 유형 처리 |
| Tool Selection | 요청에 필요한 Tool 선택 |
| Tool Execution | RAG 또는 MCP Tool 최소 1회 호출 |
| Iteration Limit | 최대 반복 횟수 초과 방지 |
| Loop Prevention | 동일 Tool 무한 반복 방지 |
| Failure Handling | 실패 이유를 최종 응답에 반영 |
| Tool Trace | 사용한 Tool 목록 표시 |
| Execution Log | Agent 실행 과정 확인 가능 |

### 11.6 Integration

| 대상 | 기대 동작 |
|---|---|
| AI로 점검 | 작성 화면에서 Agent 실행 |
| Retrieval | 유사 Post 검색 |
| MCP | 관련 Post 상세 정보 조회 |
| AI Recommendation | 중복 판단, 제목 및 Tag 추천 |
| Citation | 관련 Post 및 사용한 Tool 표시 |
| Post Creation | AI 제안을 참고한 Post 작성 |

### 11.7 Final Acceptance Criteria

| 항목 | 완료 기준 |
|---|---|
| Application | 브라우저에서 실행 가능한 웹 애플리케이션 |
| Seed Data | Database에 Post 30개 이상 |
| RAG | 필수 기능 구현 및 검증 |
| MCP | 최소 3개의 Tool 구현 및 검증 |
| Agent | 최소 4가지 요청 유형 처리 |
| Integration | 웹 UI에서 통합 시나리오 시연 가능 |
| Testing | 테스트 질문 5개와 실행 결과 |
| Documentation | README에 구현 방식, 학습 내용, 한계점 기록 |

### 11.8 Verification Commands

```bash
pytest
ruff check
ruff format --check
```

---

## 12. Architecture Decision Records

| ADR | 결정 |
|---|---|
| [ADR-0001](./adr/0001-post-comment-append-only.md) | Post와 Comment는 수정 및 삭제하지 않는다. |
| [ADR-0002](./adr/0002-tags-stored-as-strings-in-post-tags.md) | Tag는 별도 Master Table 없이 post_tags에 문자열로 저장한다. |
| [ADR-0003](./adr/0003-mcp-tools-delegate-generation-to-agent.md) | MCP Tool은 생성형 LLM을 호출하지 않고, 생성과 판단은 Agent가 맡는다. |

주요 설계 결정의 선택 근거, 대안 및 Trade-off는 ADR에서 관리한다.
