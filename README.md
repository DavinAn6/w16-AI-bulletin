# AI 게시판 도우미

크래프톤 정글 Week 16 개인 과제. 학습 게시판을 만들고, 그 게시판 데이터를 활용하는 AI 도우미(RAG, MCP, Agent)를 붙인다.

게시판은 AI 기능의 데이터 원천이 되도록 단순하게 만들었다. 목표는 게시판 자체가 아니라 RAG, MCP, Agent의 원리를 이해하고 직접 구현하는 것이다.

## 진행 상황

| 단계 | 내용 | 상태 |
|---|---|---|
| Day 1 | 게시판 웹앱 (목록, 상세, 작성, 댓글, Tag 필터) | 구현 완료 |
| Day 2 | Gemini API 연결, Post를 RAG 문서로 변환, Embedding 생성 | 예정 |
| Day 3 | RAG 질의응답과 AI 도우미 화면 | 예정 |
| Day 4 | MCP Tool 구현 | 예정 |
| Day 5 | Agent와 통합 시나리오 | 예정 |

## 기술 스택

| 영역 | 기술 |
|---|---|
| Language | Python 3.14 |
| Backend | FastAPI |
| Frontend | HTML, CSS, JavaScript (fetch) |
| Database | SQLite (`sqlite3`, ORM 없이 SQL 직접 작성) |
| 테스트 | pytest, FastAPI TestClient, httpx2 |
| 코드 검사 | Ruff |

Day 2 이후에 Gemini API(`google-genai`), NumPy, MCP Python SDK v2(stdio)를 추가한다.

## 실행 방법

Windows PowerShell 기준이다. Python 3.14가 필요하다.

```powershell
# 1. 가상 환경 만들기 (3.14를 지정해서 실행)
py -V:3.14 -m venv .venv

# 2. 가상 환경 켜기
.venv\Scripts\Activate.ps1

# 3. 패키지 설치
pip install -r requirements.txt

# 4. seed data 넣기 (게시글 36개, 댓글 90개)
python -m scripts.seed

# 5. 서버 실행
uvicorn app.main:app --reload
```

서버를 실행하면 아래 주소로 접속한다.

| 주소 | 설명 |
|---|---|
| http://127.0.0.1:8000/ | 게시판 화면 |
| http://127.0.0.1:8000/docs | API 문서 (FastAPI 자동 생성) |

문제가 생기면 먼저 아래를 확인한다.

- `Activate.ps1`이 스크립트 실행 정책 때문에 막히면 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`를 한 번 실행하거나, 명령 프롬프트(cmd)에서 `.venv\Scripts\activate.bat`을 사용한다.
- `python -m scripts.seed`는 기존 Post와 Comment를 모두 지우고 처음 상태로 되돌린다. 직접 작성한 글도 사라진다.
- DB 파일(`data/bulletin.db`)은 처음 실행할 때 생성되며 Git에는 포함되지 않는다.

## 테스트

```powershell
pytest
ruff check
ruff format --check
```

테스트는 FastAPI TestClient로 API를 호출해 상태 코드와 응답 JSON을 검증한다. 테스트마다 임시 DB 파일을 쓰므로 실제 `data/bulletin.db`는 바뀌지 않는다.

## 폴더 구조

```text
w16-AI-bulletin/
├── app/
│   ├── main.py          FastAPI 앱, 라우트, 입력 검증, 정적 파일 서빙
│   ├── db.py            DB 연결, SQL 함수, Tag 정규화 (FastAPI에 의존하지 않음)
│   ├── schema.sql       테이블 정의
│   └── static/          화면별 HTML, JS와 공통 JS, CSS
├── scripts/seed.py      DB 초기화와 seed data 적재
├── data/seed_posts.json seed 원본
├── tests/               API 테스트
├── docs/                PRD, ADR (설계 결정 기록)
└── GLOSSARY.md          용어 정의
```

`db.py`가 FastAPI에 의존하지 않는 이유는 Web API, seed script, 이후의 RAG 문서 변환과 MCP server가 같은 데이터 접근 함수를 재사용하기 위해서다.

## API

| Method | Path | 설명 |
|---|---|---|
| GET | `/api/posts` | Post 목록 (최신순). `?tag=rag`로 Tag 필터 |
| GET | `/api/posts/{id}` | Post 상세 (Comment 포함) |
| POST | `/api/posts` | Post 작성 |
| POST | `/api/posts/{id}/comments` | Comment 작성 |

입력 검증은 Pydantic으로 한다.

| 필드 | 규칙 |
|---|---|
| Post 제목 | 1~100자 |
| Post 본문 | 1~5,000자 |
| 작성자 | 1~30자 |
| Comment 본문 | 1~1,000자 |
| Tag | 정규화 후 최대 5개, 각 20자 이하 |

없는 Post는 404, 입력 검증 실패는 422를 반환한다.

## 데이터 모델

테이블은 `posts`, `comments`, `post_tags` 3개다.

- Post와 Comment는 저장 후 수정하거나 삭제하지 않는다. RAG 인덱스를 새 글 추가만 고려하면 되도록 하기 위한 결정이다. ([ADR-0001](docs/adr/0001-post-comment-append-only.md))
- Tag는 별도 테이블 없이 `post_tags`에 소문자 문자열로 저장한다. ([ADR-0002](docs/adr/0002-tags-stored-as-strings-in-post-tags.md))
- Tag는 저장할 때 앞뒤 공백과 앞의 `#`을 지우고 소문자로 바꾼 뒤 중복을 뺀다. (`#RAG`와 `rag`는 같은 Tag)

## 설계 문서

- [PRD](docs/PRD.md): 범위, 구조, API, 테스트 기준
- [ADR](docs/adr/): 주요 설계 결정과 이유
- [GLOSSARY](GLOSSARY.md): Post, Comment, Author, Tag 용어

## 구현하며 배운 점

Day 5 이후에 작성한다.

## 한계점과 개선 아이디어

Day 5 이후에 작성한다.