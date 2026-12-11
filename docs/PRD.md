# AI Bulletin Board — PRD

> 크래프톤 정글 Week 16 · AI 게시판 도우미
>
> 관련 문서: [GLOSSARY](../GLOSSARY.md) · [ADR](./adr/)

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
| 키워드 검색 UI | MCP 검색 기능으로 우선 구현 |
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
| MCP | MCP Python SDK v2, stdio |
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
- MCP SDK v2의 서버 클래스는 `MCPServer`를 기준으로 한다.

---

## 3. System Architecture

### 3.1 전체 구조

현재 확정된 게시판 Architecture는 다음과 같다.

```text
              Browser
       HTML / CSS / JavaScript
                 │
                 │ HTTP / JSON
                 ▼
           app/main.py
              FastAPI
     Routing / Input Validation
          Static File Serving
                 │
                 ▼
            app/db.py
       Database Connection
          SQL Functions
        Tag Normalization
                 │
                 │ SQL
                 ▼
              SQLite
    posts / comments / post_tags
```

### 3.2 Module Responsibilities

| 모듈 | 책임 |
|---|---|
| `app/main.py` | FastAPI 앱 생성, Routing, 요청 검증, 정적 파일 서빙 |
| `app/db.py` | DB 연결, SQL 실행, 데이터 접근, Tag 정규화 |
| `app/schema.sql` | Database Schema 정의 |
| `app/static/` | Frontend 화면 및 API 호출 |
| `scripts/seed.py` | DB 초기화 및 Seed Data 적재 |
| `tests/` | 기능 및 동작 검증 |

### 3.3 데이터 접근 및 확장 구조

```text
  Web API        RAG        MCP Server
     │            │              │
     └────────────┼──────────────┘
                  ▼
                db.py
                  │
                  ▼
                SQLite
```

`db.py`는 FastAPI에 의존하지 않는다.

Web API, RAG Document 변환, MCP Server, Seed Script에서 동일한 데이터 접근 함수를 재사용한다.

MCP Server는 별도 프로세스에서 stdio Transport를 통해 실행한다.

### 3.4 Request Flow

Post 작성 요청을 기준으로 한다.

```text
new.html / new.js
    │ POST /api/posts
    ▼
main.py
    ├─ Pydantic 입력 검증
    ├─ 요청 전용 DB Connection 확보
    ▼
db.create_post()
    ├─ posts INSERT
    ├─ post_tags INSERT
    └─ Transaction Commit
    ▼
main.py
    │ 저장된 Post 반환 (201)
    ▼
new.js
    └─ 새 Post 상세 화면으로 이동
```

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
| Transaction | Post와 Tag 저장을 하나의 Transaction으로 처리 |

FastAPI의 동기 Dependency와 Route가 서로 다른 Thread에서 실행될 수 있으므로 `check_same_thread=False`를 사용한다.

Schema는 `CREATE TABLE IF NOT EXISTS`를 사용하여 서버 시작 시 반복 실행할 수 있도록 한다.

### 3.6 Project Structure

```text
w16-AI-bulletin/
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── db.py
│   ├── schema.sql
│   └── static/
│       ├── index.html
│       ├── index.js
│       ├── post.html
│       ├── post.js
│       ├── new.html
│       ├── new.js
│       ├── common.js
│       └── style.css
├── data/
│   ├── seed_posts.json
│   └── bulletin.db
├── scripts/
│   └── seed.py
├── tests/
│   ├── conftest.py
│   └── test_api.py
├── docs/
│   ├── PRD.md
│   └── adr/
├── GLOSSARY.md
├── README.md
├── requirements.txt
├── pyproject.toml
└── .gitignore
```

`bulletin.db`는 실행 시 생성하며 Git에서 제외한다.

---

## 4. Data Model

### 4.1 Entity Relationship

```text
                posts
                  │
                  │
        ┌─────────┴─────────┐
        │ 1:N               │ 1:N
        ▼                   ▼
     comments            post_tags
```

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

실제 SQL 정의는 [schema.sql](../app/schema.sql)을 기준으로 한다.

### 4.3 Data Rules

| 항목 | 규칙 |
|---|---|
| Post / Comment | Append-only. 수정 및 삭제 불가 |
| ID | Database에서 자동 부여하는 정수 |
| Author | 계정이 아닌 임의의 이름 문자열 |
| Tag | 소문자 문자열로 저장 |
| created_at | ISO 8601, 초 단위, 서버 로컬 시간, 시간대 표기 없음 |
| Referential Integrity | 존재하는 Post에만 Comment 및 Tag 연결 가능 |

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
| POST | `/api/rag/ask` | RAG 질의응답 | 미확정 |
| POST | `/api/agent/run` | Agent 실행 | 미확정 |

RAG 및 Agent Endpoint의 세부 Request와 Response 구조는 미확정이다.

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

### 5.6 Input Validation

| Field | Validation |
|---|---|
| Post title | 1~100자 |
| Post body | 1~5,000자 |
| Comment body | 1~1,000자 |
| author | 1~30자 |
| tags | 정규화 후 0~5개 |
| Tag name | 1~20자 |

- 문자열의 앞뒤 공백을 제거한 후 검증한다.
- 공백만 있는 문자열은 거부한다.
- `tags`는 생략 가능하며 기본값은 빈 배열이다.
- Tag의 개수와 길이는 Normalization 이후에 검사한다.

### 5.7 Error Response

FastAPI 기본 오류 응답 형식을 사용한다.

| 상황 | Status |
|---|---|
| 존재하지 않는 Post 조회 | 404 |
| 존재하지 않는 Post에 Comment 작성 | 404 |
| 입력값 검증 실패 | 422 |
| 숫자가 아닌 Post ID | 422 |

404 Response:

```json
{
  "detail": "게시글을 찾을 수 없습니다."
}
```

422는 FastAPI가 생성하는 `detail` 배열을 사용한다. 각 항목에는 `loc`, `msg` 등이 포함된다.

별도의 Error Response 형식이나 Exception Handler는 도입하지 않는다.

MCP Tool 및 Agent의 오류 응답 방식은 별도로 정의한다.

---

## 6. Frontend Specification

### 6.1 Screen Overview

| 화면 | 파일 | 기능 |
|---|---|---|
| 목록 | `index.html`, `index.js` | Post 목록 및 Tag Filter |
| 상세 | `post.html`, `post.js` | 본문, Comment 조회 및 작성, AI 요약 |
| 작성 | `new.html`, `new.js` | Post 작성, AI로 점검 |
| AI 도우미 | 미확정 | RAG 질문, 답변, 참고 Post 표시 |

AI 요약 및 AI로 점검의 세부 UI와 동작 방식은 미확정이다.

### 6.2 Screen Layout

#### 목록 화면

```text
AI 게시판                         [+ 글쓰기]

전체 게시글 (N)                  [필터 해제]

┌────────────────────────────────────────┐
│ Post 제목                     댓글 개수 │
│ #tag1 #tag2                            │
│ Author · 작성일                        │
└────────────────────────────────────────┘
```

- Tag 클릭 시 해당 Tag가 붙은 Post만 조회한다.
- 빈 목록 및 API 오류에 대한 안내를 표시한다.

#### 상세 화면

```text
← 목록으로

Post 제목
Author · 작성일
#tag1 #tag2

──────────────────────────────────────────
Post 본문
──────────────────────────────────────────
[AI 요약]

Comment (N)
┌────────────────────────────────────────┐
│ Author · 작성일                        │
│ Comment 내용                           │
└────────────────────────────────────────┘

Author 입력
Comment 입력
                              [댓글 작성]
```

- Comment가 없으면 빈 목록을 숨긴다.
- AI 요약 결과 표시 방식은 미확정이다.

#### 작성 화면

```text
← 목록으로

새 글 쓰기

Author    [                           ]
제목      [                           ]
본문      [                           ]
          [                           ]
Tag       [                           ]

                [AI로 점검] [저장] [취소]
```

- Tag는 쉼표로 구분하여 입력한다.
- AI로 점검의 결과 표시 방식은 미확정이다.

#### AI 도우미 화면

```text
질문 입력
[                                     ]
                              [질문하기]

답변
┌────────────────────────────────────────┐
│ 게시판 데이터를 근거로 생성한 답변     │
└────────────────────────────────────────┘

참고 Post
- Post ID · 제목
- Post ID · 제목
```

AI 도우미 화면은 필수 구성 요소만 정의하며 세부 UI는 미확정이다.

### 6.3 User Flow

```text
목록 ── 제목 클릭 ──▶ 상세
 │                    │
 │                    └─ Comment 작성 → 상세 갱신
 │
 └─ 글쓰기 ──▶ 작성 ── 저장 ──▶ 새 Post 상세
                                  │
                                  └─ 목록으로 이동
```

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

```text
seed_posts.json
       │
       ▼
scripts/seed.py
       ├─ 기존 테이블 삭제
       ├─ Schema 재생성
       ├─ 작성일 순으로 정렬
       ├─ Post 및 Comment 저장
       └─ 적재된 데이터 개수 출력
```

- Seed Script도 `db.py`의 기존 함수를 재사용한다.
- 서버 시작 시 자동으로 Seed Data를 적재하지 않는다.
- Database에는 최소 30개 이상의 Post가 존재해야 한다.
- AI 기능 검증 및 시연에 필요한 사례 데이터를 추가할 수 있다.

> Seed Script 실행 시 기존 Post와 Comment가 삭제되고 ID가 초기화된다.

---

## 8. RAG Specification

> LMS 필수 요구사항 및 확정 기술을 정의한다. 세부 구현 방식은 미확정이다.

### 8.1 Objective

게시판 데이터를 검색하여 LLM 답변의 근거로 사용하고, 사용자에게 참고 Post를 제공한다.

### 8.2 Processing Flow

```text
Indexing

Post / Comment / Tag
         │
         ▼
      Document
         │
         ▼
       Chunk
         │
         ▼
   Embedding Model
         │
         ▼
     RAG Index


Retrieval & Generation

사용자 질문
     │
     ▼
Query Embedding
     │
     ▼
Similarity 비교 ◀── RAG Index
     │
     ▼
Top-k Chunk 검색
     │
     ▼
Context 구성
     │
     ▼
질문 + Context
     │
     ▼
    LLM
     │
     ▼
답변 + 참고 Post
```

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
| LLM Model ID | 미확정 |
| Embedding Model ID | 미확정 |
| Document 구조 | 미확정 |
| Metadata 구조 | 미확정 |
| Chunk Size / Overlap | 미확정 |
| Similarity Metric | 미확정 |
| Top-k | 미확정 |
| Vector 저장 방식 | 미확정 |
| Index 갱신 정책 | 미확정 |
| 근거 부족 판단 기준 | 미확정 |

---

## 9. MCP Specification

> LMS 필수 요구사항 및 확정 기술을 정의한다. Tool 선정과 세부 인터페이스는 미확정이다.

### 9.1 Objective

게시판 기능을 AI가 호출할 수 있는 MCP Tool로 제공한다.

### 9.2 Architecture

```text
MCP Client
     │
     │ MCP / stdio
     ▼
MCP Server
     │
     ├─ Tool 선택 및 실행
     ├─ 입력값 검증
     └─ 결과 또는 오류 반환
     │
     ▼
게시판 데이터 및 관련 기능
```

### 9.3 Tool Candidates

다음 Tool 중 최소 3개를 구현한다.

| Tool | 역할 |
|---|---|
| `search_posts` | 키워드, Tag, 기간으로 Post 검색 |
| `get_post` | Post ID로 본문 및 Comment 조회 |
| `summarize_thread` | Post 및 Comment 요약 |
| `suggest_tags` | 제목과 본문을 기반으로 Tag 추천 |
| `detect_duplicate` | 새 Post와 유사한 기존 Post 탐지 |
| `create_post_draft` | 제목, 본문 구조, Tag 초안 생성 |

### 9.4 Functional Requirements

- 최소 3개의 Tool을 구현한다.
- Tool 입력값 검증을 수행한다.
- 실패 시 오류 응답을 반환한다.
- Tool 호출 로그를 기록한다.
- 테스트 코드, 로컬 Script 또는 Agent 호출로 요청과 응답을 검증할 수 있어야 한다.

### 9.5 Technical Specification

| 항목 | 결정 |
|---|---|
| SDK | MCP Python SDK v2 |
| Transport | stdio |
| Execution | FastAPI와 별도 프로세스 |
| Data Access | 기존 `db.py` 함수 재사용 |
| Tool 목록 | 미확정 |
| Tool Input / Output Schema | 미확정 |
| Error Response | 미확정 |
| Logging | 미확정 |

---

## 10. Agent Specification

> LMS 필수 요구사항을 정의한다. 세부 판단 및 실행 로직은 미확정이다.

### 10.1 Objective

사용자의 자연어 요청을 이해하고 필요한 RAG 또는 MCP Tool을 선택하여 최종 결과를 생성한다.

### 10.2 Processing Flow

```text
사용자 요청
     │
     ▼
요청 유형 분류
     │
     ▼
필요한 작업 판단
     │
     ▼
Tool 선택 및 실행 ◀──┐
     │               │
     ▼               │
실행 결과 확인        │
     │               │
     ├─ 추가 작업 ───┘
     │
     └─ 완료 또는 종료 조건 충족
                     │
                     ▼
                  최종 답변
```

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

### 10.6 Integration Scenario

사용자가 작성하려는 Post를 AI로 점검하고, 관련 정보를 바탕으로 작성 여부를 판단할 수 있어야 한다.

```text
Post 작성 화면
     │
     ▼
질문 초안 입력
     │
     ▼
[AI로 점검]
     │
     ▼
Agent
     ├─ 유사 Post 검색
     ├─ MCP Tool로 Post 상세 조회
     └─ 검색 및 조회 결과 분석
     │
     ▼
AI 제안 표시
     │
     ▼
사용자가 제안을 참고하여 Post 저장
```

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

### 11.4 MCP

| 대상 | 기대 동작 |
|---|---|
| Tool Execution | 최소 3개의 Tool 정상 동작 |
| Input Validation | 잘못된 입력값 거부 |
| Error Response | Tool 실패 시 오류 반환 |
| Logging | Tool 호출 내역 확인 가능 |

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

주요 설계 결정의 선택 근거, 대안 및 Trade-off는 ADR에서 관리한다.
