# AI 게시판 도우미 PRD

> 상태: Day 1 구현 완료, 브라우저 수동 체크리스트 확인 전 (2026-12-11)
> 용어는 [GLOSSARY.md](../GLOSSARY.md), 주요 결정 배경은 [docs/adr/](adr/)를 따른다.

## 1. 개요

크래프톤 정글 학습 게시판을 만들고, 그 위에 게시판 데이터를 근거로 답하고 글쓰기를 돕는 AI 도우미를 붙인다. 목적은 게시판 자체가 아니라 게시판 데이터가 RAG 검색, MCP tool 호출, Agent 판단에 어떻게 쓰이는지 직접 구현하고 설명하는 것이다. 그래서 게시판은 AI 기능의 데이터 원천 역할을 할 만큼만 단순하게 만든다.

### 단계별 계획

| 단계 | 목표 | 완료 확인 |
|---|---|---|
| Day 1 | 게시판 웹앱 기본 구현 | 목록, 상세, 작성, 댓글 API와 화면이 동작한다 |
| Day 2 | LLM API 연결과 RAG 준비 | 단순 LLM 호출이 되고, 게시글을 RAG 문서로 변환한다 |
| Day 3 | RAG 질의응답, AI 도우미 화면 | 질문에 관련 게시글과 출처 있는 답변이 나온다 |
| Day 4 | MCP tool 구현 | 게시글 검색, 상세 조회, 태그 추천 등 tool 3개 이상이 동작한다 |
| Day 5 | Agent와 통합 시나리오 | 브라우저에서 Agent가 tool을 사용해 최종 제안을 만든다 |

이 문서는 Day 1 설계를 확정한 상태이며, Day 2 이후 설계는 해당 단계에서 이 문서에 추가한다.

## 2. 기술 스택

| 구분 | 선택 | 비고 |
|---|---|---|
| Language | Python 3.14 | 개발 PC: 3.14.10 |
| Backend | FastAPI | 게시판 API는 동기 `def`로 작성, 비동기는 필요한 곳에만 |
| Frontend | HTML + CSS + JavaScript, fetch | 화면별 HTML 파일(MPA) |
| Database | SQLite, `sqlite3` + SQL | ORM 미사용 |
| LLM / Embedding | Gemini API, `google-genai` | Day 2 도입 |
| Vector Search | NumPy | 유사도와 Top-k 직접 구현, Day 2~3 |
| MCP | 공식 MCP Python SDK v2, stdio | Day 4 도입. v2부터 서버 클래스명이 `FastMCP` → `MCPServer` |
| Agent | Python 직접 구현 | Day 5 |
| 개발 도구 | venv, pip + `requirements.txt`, python-dotenv, Ruff, pytest | python-dotenv는 Day 2 도입 |
| CI | GitHub Actions | 도입 시점 미정 |

- 모든 패키지는 Python 3.14 Windows용 wheel 제공을 확인했다(2026-12-11, PyPI 기준).
- `requirements.txt`에는 버전을 `==`로 고정한다. 패키지는 실제로 쓰는 단계에 추가한다.
- Day 1 의존성: `fastapi`, `uvicorn`, `pytest`, `httpx2`, `ruff`
- `httpx2`는 FastAPI `TestClient`가 현재 요구하는 HTTP client다. `httpx`만 설치하면 deprecation 경고가 난다.

## 3. Day 1 범위

### 구현

- 게시글 목록, 상세, 작성 화면과 API
- 댓글 작성 API와 상세 화면의 댓글 폼
- Tag 필터: Tag 배지를 누르면 그 Tag가 붙은 글만 목록에 표시. 같은 DB 함수를 Day 4 MCP `search_posts`가 재사용한다.
- Seed data 36개 적재 Script

### 이후 단계에서 추가

- AI 도우미 화면(Day 3)
- 상세 화면 "AI 요약" 버튼, 작성 화면 "AI로 점검" 버튼(Day 3~5): 버튼의 동작 방식을 설계하는 날 함께 추가한다. 동작하지 않는 버튼을 미리 두지 않는다.
- RAG, MCP, Agent 관련 API와 모듈

### 과제 전체에서 제외

| 기능 | 제외 이유 |
|---|---|
| 게시글·댓글 수정, 삭제 | 데이터가 추가만 되어야 RAG 인덱스 동기화가 단순해진다([ADR-0001](adr/0001-post-comment-append-only.md)) |
| 회원가입, 로그인 | 작성자는 임의 문자열로 충분하다 |
| Pagination | 게시글이 수십 개 규모다 |
| 키워드 검색 UI | 키워드·기간 검색은 Day 4 MCP `search_posts`에서 다루고, 화면 기능이 필요한지는 그때 다시 판단한다 |

## 4. Data Model

```
posts                      comments                    post_tags
─────────────────          ─────────────────           ─────────────────
id          PK             id          PK              post_id  FK → posts.id
title                      post_id     FK → posts.id   name
body                       author                      PK(post_id, name)
author                     body
created_at                 created_at
```

```sql
CREATE TABLE IF NOT EXISTS posts (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    title      TEXT NOT NULL,
    body       TEXT NOT NULL,
    author     TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS comments (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id    INTEGER NOT NULL REFERENCES posts(id),
    author     TEXT NOT NULL,
    body       TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS post_tags (
    post_id INTEGER NOT NULL REFERENCES posts(id),
    name    TEXT NOT NULL,
    PRIMARY KEY (post_id, name)
);
```

### 데이터 규칙

- **Post와 Comment는 추가만 한다.** 수정·삭제하지 않는다([ADR-0001](adr/0001-post-comment-append-only.md)).
- **Tag는 `post_tags`에 소문자 문자열로 저장한다.** 별도 `tags` 테이블은 두지 않는다([ADR-0002](adr/0002-tags-stored-as-strings-in-post-tags.md)).
- **Tag 정규화**: 저장 전 아래 순서로 처리한다. 이후 MCP tool과 Agent도 같은 규칙을 쓴다.
  1. 앞뒤 공백 제거
  2. 앞의 `#` 제거(`##`처럼 여러 개여도 모두), 이어서 남은 앞뒤 공백 다시 제거(`# rag` → `rag`)
  3. 소문자 변환
  4. 빈 값 제거
  5. 중복 제거(입력 순서 유지)

  예: `["#RAG", " rag ", "Embedding", ""]` → `["rag", "embedding"]`
- **`created_at`**: ISO 8601 문자열, 초 단위, 시간대 표기 없음(`2026-12-11T14:30:00`, 서버 로컬 시간). 서버가 저장 시점에 정한다. Seed만 원본 JSON의 과거 날짜를 그대로 넣는다.
- **`id`**: 정수, DB가 자동 부여한다.
- **참조 무결성**: 연결마다 `PRAGMA foreign_keys = ON`을 실행해 존재하지 않는 Post에 댓글이나 Tag가 연결되지 않게 한다.

## 5. API

### Endpoint

| Method | Path | 역할 | 성공 |
|---|---|---|---|
| GET | `/api/posts` | 게시글 목록. `?tag=rag`로 Tag 필터 | 200 |
| GET | `/api/posts/{id}` | 게시글 상세(댓글 포함) | 200 |
| POST | `/api/posts` | 게시글 작성 | 201 |
| POST | `/api/posts/{id}/comments` | 댓글 작성 | 201 |

### 응답 형태

`GET /api/posts`는 최신 글 먼저 정렬한다(`created_at` 내림차순, 같으면 `id` 내림차순). 목록 화면에 본문이 필요 없으므로 `body`는 포함하지 않는다.

`tag` Query parameter를 주면 그 Tag가 붙은 글만 돌려준다. 값은 저장할 때와 같은 규칙으로 정규화하므로 `?tag=%23RAG`(`#RAG`)도 `rag`로 찾는다. 정규화 후 빈 값이면 필터 없이 전체를 돌려주고, 해당 글이 없으면 빈 배열이다.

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

`GET /api/posts/{id}`의 댓글은 오래된 순이다. `POST /api/posts`의 응답도 같은 형태다(`comments: []`).

```json
{
  "id": 36,
  "title": "RAG에서 chunk size는 어떻게 정하나요?",
  "body": "문서를 나눌 때 chunk size와 overlap 기준이 궁금합니다.",
  "author": "용맹한 족제비",
  "tags": ["rag", "embedding"],
  "created_at": "2026-12-11T09:30:00",
  "comments": [
    { "id": 80, "author": "졸린 수달", "body": "overlap을 조금 두면 맥락 보존에 도움이 됩니다.", "created_at": "2026-12-11T10:00:00" }
  ]
}
```

### Request와 입력 검증

```json
POST /api/posts            { "title": "...", "body": "...", "author": "...", "tags": ["rag", "embedding"] }
POST /api/posts/{id}/comments   { "author": "...", "body": "..." }
```

문자열은 앞뒤 공백을 제거한 뒤 길이를 검사한다. 공백만 있는 값은 빈 값으로 보고 거부한다. 요청에 `id`나 `created_at`이 있어도 무시한다.

| 필드 | 규칙 |
|---|---|
| `title` | 1~100자 |
| `body` (게시글) | 1~5,000자 |
| `author` | 1~30자 |
| `body` (댓글) | 1~1,000자 |
| `tags` | 생략 가능(기본 `[]`). 정규화 후 0~5개, 각 1~20자 |

### 오류 응답

FastAPI 기본 형식을 그대로 쓴다. 별도 오류 형식이나 Exception handler는 만들지 않는다.

| 상황 | 상태 | 본문 |
|---|---|---|
| 없는 게시글 조회, 없는 게시글에 댓글 | 404 | `{"detail": "게시글을 찾을 수 없습니다."}` |
| 입력 검증 실패, 숫자가 아닌 `id` | 422 | `{"detail": [{"loc": [...], "msg": "...", ...}]}` (FastAPI 자동 생성) |

Frontend는 `detail`이 문자열이면 그대로, 배열이면 항목별 `loc`과 `msg`를 표시한다. 브라우저 입력창에 `required`와 `maxlength`를 두어 대부분의 입력 실수는 요청 전에 막는다.

이 형식은 HTTP API에만 적용한다. MCP tool 오류 응답과 Agent 실패 처리는 각 단계에서 정한다.

## 6. Architecture

### 모듈 책임

| 모듈 | 책임 | 의존 |
|---|---|---|
| `app/main.py` | FastAPI 앱 생성, Pydantic 요청 모델과 입력 검증, 라우트, 정적 파일 서빙 | FastAPI, `db.py` |
| `app/db.py` | SQLite 연결, 테이블 생성, 게시판 SQL 함수, Tag 정규화 | `sqlite3`만 |
| `app/schema.sql` | 테이블 정의 | - |
| `scripts/seed.py` | DB 초기화 후 Seed 적재 | `db.py` |
| `app/static/` | 화면 HTML, JS, CSS | - |

`db.py`는 FastAPI에 의존하지 않는다. Day 4의 MCP server는 FastAPI와 별도 프로세스(stdio)로 실행되므로, 게시판 SQL을 FastAPI 밖에 두어야 MCP server, RAG 문서 변환, Seed script가 같은 함수를 재사용할 수 있다. 서비스 계층이나 Repository 같은 추가 계층은 두지 않는다.

### 요청 처리 흐름 (게시글 작성 예)

```
new.html + new.js
   │  fetch POST /api/posts
   ▼
main.py 라우트 (동기 def, FastAPI threadpool에서 실행)
   │  Pydantic: 공백 제거, 길이 검사, Tag 정규화 → 실패 시 422
   │  요청 전용 DB 연결을 dependency로 받음
   ▼
db.create_post(conn, title, body, author, tags)
   │  with conn: posts INSERT → post_tags INSERT (한 트랜잭션, 실패 시 전부 취소)
   ▼
생성된 게시글 → 201 응답
   ▼
new.js: post.html?id={새 id}로 이동
```

### DB 연결

- 요청마다 연결을 새로 열고 응답 후 닫는다(`yield` dependency). 요청끼리 연결을 공유하지 않는다.
- FastAPI는 동기 dependency와 라우트를 서로 다른 thread에서 실행할 수 있으므로 `check_same_thread=False`로 연결한다(FastAPI 공식 문서 권장 방식).
- `row_factory = sqlite3.Row`, `PRAGMA foreign_keys = ON`을 연결 직후 설정한다.
- SQL Parameter는 `?` placeholder와 tuple로 통일한다.
- DB 경로는 `db.py`의 상수 하나(`data/bulletin.db`)로 두고, 테스트에서 이 값만 임시 경로로 바꾼다.
- 테이블은 서버 시작 시(FastAPI lifespan) `schema.sql`을 실행해 만든다. `IF NOT EXISTS`이므로 반복 실행해도 안전하다.

## 7. 화면

화면마다 HTML 파일 하나, JS 파일 하나를 둔다. FastAPI가 API 라우트와 같은 서버에서 정적 파일로 서빙하므로 CORS 설정이 필요 없다.

```
공통 헤더:  [AI 게시판]  목록 | 글쓰기        (Day 3에 "AI 도우미" 추가)

index.html (목록)
  AI 게시판 / 한 줄 소개                          [+ 글쓰기]
  전체 게시글 (N)        ← index.html?tag=rag 이면 "#rag 게시글 (N)  [필터 해제 ✕]"
  [카드] 제목(카드 전체가 상세 링크)              (댓글 N)
         #태그 배지들
         작성자 · 작성일
  [카드] ...

post.html?id=3 (상세)
  (← 목록으로)
  제목
  작성자 · 작성일
  #태그 배지들
  ──────── 본문
  댓글 (N)
  [카드] 작성자 작성일 / 내용   ... (댓글이 없으면 숨김)
  [카드] 댓글 폼: 작성자, 내용, [댓글 작성]

new.html (작성)
  (← 목록으로)
  새 글 쓰기 / 안내 문구
  [카드] 작성자, 제목, 본문, 태그(쉼표로 구분), [저장] [취소]
```

### 사용자 동선

```
목록 ──제목 클릭──▶ 상세 ──댓글 작성──▶ 상세(다시 불러오기)
  │
  └──글쓰기──▶ 작성 ──저장──▶ 새 글 상세 ──목록──▶ 목록(새 글이 맨 위)
```

### 화면 규칙

- **XSS 방지**: 사용자 입력은 항상 `textContent`로 넣는다. `innerHTML`에 사용자 입력을 넣지 않는다.
- **줄바꿈**: 본문과 댓글 줄바꿈은 CSS `white-space: pre-wrap`으로 유지한다.
- **댓글 저장 후 갱신**: `GET /api/posts/{id}`를 다시 호출해 상세 화면 전체를 다시 그린다. 화면을 그리는 함수를 하나로 유지하기 위해서다.
- **오류와 중복 저장**: 오류는 폼 위에 표시하고 입력 내용은 지우지 않는다. 요청 중에는 저장 버튼을 비활성화해 중복 저장을 막는다.
- **작성일 표시**: `2026-12-11 14:30` 형식으로 표시한다.
- **공통 코드**: fetch 호출, 오류 표시, 날짜 형식 변환은 `common.js`에 둔다.
- **스타일**: CSS 라이브러리 없이 `style.css` 하나로 작성한다. 폰트는 Pretendard(jsDelivr CDN, v1.3.9)를 쓰고, 불러오지 못하면 시스템 폰트(맑은 고딕 등)로 표시된다. 미색 바탕에 흰 둥근 카드, 떠 있는 알약형 헤더, 검정 주 버튼, 라임색 개수 배지를 쓴다. 태그는 문자열마다 정해진 파스텔 색(6가지)으로 표시한다. 모바일 폭에서도 깨지지 않게 한다. 색과 간격은 CSS 변수로 모아 이후 AI 도우미 화면도 같은 class(`card`, `button`, `form`, `tag`, `badge` 등)를 재사용한다.

## 8. Seed Data

- **원본**: `data/seed_posts.json` (Git에 포함). 게시글마다 `title`, `body`, `author`, `tags`, `created_at`, `comments[]`(`author`, `body`, `created_at`)를 둔다. `id`는 적재 시 DB가 부여한다.
- **적재**: `python -m scripts.seed`. 테이블을 지우고 다시 만든 뒤 JSON을 `created_at` 순으로 적재한다. 같은 명령으로 언제든 처음 상태로 되돌릴 수 있다. 서버 시작 시 자동 적재는 하지 않는다.
- **같은 규칙 적용**: Seed도 `db.py`의 같은 함수를 거쳐 Tag 정규화 규칙이 동일하게 적용된다.

| 항목 | 내용 |
|---|---|
| 개수 | 36개 |
| 주제 | 정글 학습 Q&A, 알고리즘 스터디, 운영체제/네트워크 질문, 프로젝트 회고 각 9개 |
| 댓글 | 글마다 0~5개 |
| 작성자 | 「형용사 + 동물」 형태의 한국어 닉네임 12개 (예: `용맹한 족제비`, `졸린 수달`) |
| 작성일 | 2026-11-14 ~ 2026-12-11 사이 분산, 미래 날짜 없음 |
| 언어 | 한국어 |

Day 1 Seed는 일반적인 게시판 데이터로 구성한다. RAG, 중복 글 확인, 댓글 요약, 주간 리포트 등을 시연하기 위한 사례 글은 각 시연을 설계하는 단계에서 추가한다.

## 9. Project Setup

```
w16-AI-bulletin/
├── app/
│   ├── main.py
│   ├── db.py
│   ├── schema.sql
│   └── static/            index.html, post.html, new.html, index.js, post.js, new.js, common.js, style.css
├── scripts/seed.py
├── data/
│   ├── seed_posts.json
│   └── bulletin.db        실행 시 생성, Git 제외
├── tests/
├── docs/                  PRD.md, adr/
├── GLOSSARY.md
├── README.md
├── requirements.txt
├── pyproject.toml         Ruff 설정(target-version = "py314")
└── .gitignore             .venv/, data/*.db, __pycache__/, .env
```

### 실행 방법 (Windows PowerShell)

```powershell
& "$env:LOCALAPPDATA\Programs\Python\Python314\python.exe" -m venv .venv   # 3.14로 venv 생성
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m scripts.seed
uvicorn app.main:app --reload
# http://127.0.0.1:8000/
```

`python`이 다른 버전을 가리킬 수 있으므로 venv 생성 시에만 3.14 경로를 지정한다.

## 10. Testing

### 방식

- pytest와 FastAPI `TestClient`로 HTTP API를 호출하고 **상태 코드와 응답 JSON만** 검증한다. 라우트, 입력 검증, Tag 정규화, DB 함수, SQL이 이 경로로 함께 검증된다.
- 테스트마다 pytest `tmp_path`의 임시 DB 파일을 쓴다. `db.py`의 DB 경로 상수만 `monkeypatch`로 바꾸고, 내부 함수 mock은 쓰지 않는다. 실제 `data/bulletin.db`는 건드리지 않는다.
- 메모리 DB(`:memory:`)는 연결마다 별도 DB가 되어 요청별 연결 구조와 맞지 않으므로 쓰지 않는다.
- `db.py` 단위 테스트는 MCP server가 DB 함수를 직접 쓰는 Day 4에 추가한다.

### 테스트 항목

| API | 확인할 동작 |
|---|---|
| 목록 | 최신순 정렬, `tags` 배열, `comment_count`, Tag 필터(정규화 포함), 없는 Tag는 빈 배열 |
| 상세 | 댓글이 오래된 순으로 포함, 없는 ID는 404 |
| 글 작성 | 201과 저장된 내용, Tag 정규화(`["#RAG", " rag "]` → `["rag"]`), 빈 제목·길이 초과·Tag 6개는 422 |
| 댓글 작성 | 201, 없는 글은 404, 빈 본문은 422 |

### Day 1 완료 기준

1. `pytest` 전체 통과
2. `ruff check`, `ruff format --check` 통과
3. `python -m scripts.seed` 실행 후 게시글 30개 이상
4. 브라우저 수동 체크리스트 통과
   1. 목록에 제목, 작성자, 태그, 작성일이 보인다.
   2. 제목을 누르면 상세에 본문과 댓글이 보인다.
   3. 댓글을 작성하면 상세에 바로 반영된다.
   4. 글을 작성하면 새 글 상세로 이동한다.
   5. 목록으로 돌아가면 새 글이 맨 위에 있다.
   6. 본문에 `<script>alert(1)</script>`를 쓰면 실행되지 않고 글자로 보인다.

## 11. 미확정 사항

| 항목 | 결정 시점 |
|---|---|
| API로 작성된 새 글의 embedding 생성 시점, chunk 기준, Gemini 모델 ID | Day 2 |
| "AI 요약", "AI로 점검" 버튼의 동작과 결과 표시 위치 | Day 3~5 |
| 구현할 MCP tool(3개 이상) | Day 4 |
| 시연용 Seed 사례 글 구성 | 각 시연 설계 시 |
| 주간 리포트의 "이번 주" 기준(현재 날짜 또는 최근 게시글 날짜)과 Seed 작성일의 관계 | Day 5 |
| GitHub Actions 도입 시점 | 미정 |

## 12. 결정 기록

- [ADR-0001](adr/0001-post-comment-append-only.md): Post와 Comment는 수정·삭제하지 않는다
- [ADR-0002](adr/0002-tags-stored-as-strings-in-post-tags.md): Tag는 별도 테이블 없이 `post_tags`에 문자열로 저장한다
