# AI 게시판 도우미

크래프톤 정글 Week 16 개인 과제. 학습 게시판을 만들고, 그 게시판 데이터를 활용하는 AI 도우미(RAG, MCP, Agent)를 붙인다.

게시판은 AI 기능의 데이터 원천이 되도록 단순하게 만들었다. 목표는 게시판 자체가 아니라 RAG, MCP, Agent의 원리를 이해하고 직접 구현하는 것이다.

## 진행 상황

| 단계 | 내용 | 상태 |
|---|---|---|
| Day 1 | 게시판 웹앱 (목록, 상세, 작성, 댓글, Tag 필터) | 구현 완료 |
| Day 2 | Gemini API 연결, Post를 RAG Document와 Chunk로 변환, Embedding 생성·저장 | 구현 완료 |
| Day 3 | RAG 질의응답과 AI 도우미 화면 | 예정 |
| Day 4 | MCP Tool 구현 | 예정 |
| Day 5 | Agent와 통합 시나리오 | 예정 |

## 시스템 전체 구조

```mermaid
flowchart LR
    Browser["브라우저<br/>목록 · 상세 · 작성"] --> API["FastAPI"]
    API --> DB["app/db.py"]
    CLI["scripts/build_index.py"] --> RAG["app/rag.py"]
    RAG --> DB
    RAG --> LLM["app/llm.py"]
    LLM --> Gemini["Gemini API"]
    DB --> SQLite[("SQLite<br/>posts · comments · post_tags · chunks")]
```

브라우저에서 글이나 댓글을 저장하면 FastAPI가 게시판 테이블에 반영한다. RAG Index는 `scripts/build_index.py`가 별도로 만들어 같은 DB의 `chunks` 테이블에 저장한다.

## 핵심 구현

### Day 1. 게시판

목록에서 최신 글을 보거나 Tag로 글을 골라 볼 수 있다. 상세 화면에서는 본문과 댓글을 보고 댓글을 남긴다. 새 글을 저장하면 작성한 글의 상세 화면으로 이동한다.

### Day 2. Gemini API 연결과 RAG Index

Post 하나의 제목, Tag, 본문, 댓글 본문을 RAG Document 하나로 합친다. 기본 Seed로 Index를 만들면 다음과 같이 저장된다.

```text
게시판 DB
  ↓ 제목 · Tag · 본문 · 댓글 본문 합치기
RAG Document 36개
  ↓ 500자씩 나누고 앞 Chunk와 100자 겹치기
Chunk 40개
  ↓ Gemini Embedding API (요청당 최대 20개)
768차원 Vector 40개
  ↓ 길이를 1로 정규화하고 하나의 Transaction으로 교체
SQLite RAG Index (chunks)
```

| 설계 | 선택 이유 |
|---|---|
| SQLite + NumPy | 같은 DB에 Index를 두고 Vector 검색을 직접 구현하기 위해 |
| 768차원 | Vector 저장 크기를 줄이고 정규화를 직접 해 보기 위해 |
| 500자 / Overlap 100자 | Seed에서 긴 글을 나누고 Chunk 경계에도 앞뒤 문맥을 남기기 위해 |
| float32 BLOB | NumPy Vector를 바이트로 저장하고 같은 자료형으로 읽기 위해 |
| 수동 전체 재생성 | 현재 데이터 규모에서 Index 동기화를 단순하게 유지하기 위해 |
| Transaction | 새 Chunk를 저장하다가 실패하면 기존 Index를 유지하기 위해 |

### Day 3~5. RAG 질의응답, MCP, Agent (예정)

| 단계 | 구현할 내용 |
|---|---|
| Day 3 | 질문과 유사한 Chunk를 검색해 답변을 만들고, AI 도우미 화면에 참고 Post를 표시한다. |
| Day 4 | 게시판 기능을 AI가 호출할 수 있는 MCP Tool로 제공한다. |
| Day 5 | Agent가 요청을 판단해 필요한 RAG 또는 MCP Tool을 호출하고 결과를 정리한다. |

## 통합 시나리오 (예정)

사용자가 문맥 교환 비용에 관한 글을 작성하다가 `AI로 점검`을 누른다. Agent는 RAG로 유사한 글을 찾고 MCP Tool로 관련 글과 댓글을 조회한다. 사용자는 중복 가능성, 참고 글, 추천 제목·Tag, 사용한 Tool을 확인한 뒤 새 글을 올릴지 기존 글에 댓글을 달지 결정한다. [PRD §10.6](docs/PRD.md#106-integration-scenario)

## 검증 및 실행 결과

| 검증 항목 | Day 2 결과 |
|---|---|
| pytest | 32개 통과 |
| Ruff | `ruff check`, `ruff format --check` 통과 |
| RAG Document | 36개 |
| 저장된 Chunk | 40개 |
| 저장된 Embedding | 768차원, 정규화 후 Vector 길이 약 1 |
| 실제 Gemini Embedding API | Day 2 Index 생성 시 호출 성공 |

Day 3 구현 전에 진행한 수동 검색 실험이다. “문맥 교환 비용이 왜 스레드가 더 싼가요?”라는 질문을 저장된 Chunk와 비교했을 때 다음 3개가 가장 유사했다.

| 순위 | 검색 결과 | Cosine Similarity |
|---|---|---:|
| 1 | 34번 · 문맥 교환(context switch) 때 실제로 저장되는 것들 | 0.745 |
| 2 | 3번 · 프로세스와 스레드의 차이를 한 문장으로 정리하면? | 0.673 |
| 3 | 19번 · 웹 프록시 과제 회고: 캐시 동시성 문제 | 0.644 |

## 구현하며 배운 점

- Index를 만드는 과정과 질문으로 검색하는 과정을 나누면, 같은 게시판 데이터를 질문마다 다시 Embedding할 필요가 없다.
- 질문과 Chunk Vector의 길이를 모두 1로 맞추면 두 Vector의 내적으로 Cosine Similarity를 구할 수 있다.
- Embedding을 모두 만든 뒤에 DB를 바꾸면 API 호출 실패 시 기존 Index가 남는다. 기존 Chunk 삭제와 새 Chunk 저장을 하나의 Transaction으로 묶으면 저장 중 실패해도 이전 상태로 돌아갈 수 있다.
- 테스트에서 Gemini Client만 가짜로 바꾸면 실제 API를 호출하지 않고도 응답 검증, 정규화, DB 저장까지 확인할 수 있다.

## 한계점과 개선 아이디어

- 새 Post나 Comment는 Index를 다시 만들 때 반영된다. Comment만 추가해도 해당 Post의 RAG Document가 바뀐다.
- Chunk Size 500자와 Overlap 100자는 Seed 길이를 기준으로 정한 초기값이다. Day 3에서 질문별 검색 결과를 보고 조정한다.
- 요청당 Chunk 수를 20개로 제한해도 Gemini API의 분당 Token 한도는 넘을 수 있다.
- 검색 결과를 몇 개 쓸지, 어떤 경우에 근거 부족으로 답할지는 Day 3에서 정한다.

## 기술 스택

| 영역 | 기술 |
|---|---|
| Language | Python 3.14 |
| Backend | FastAPI |
| Frontend | HTML, CSS, JavaScript (fetch) |
| Database | SQLite (`sqlite3`, ORM 없이 SQL 직접 작성) |
| LLM / Embedding | Gemini API (`google-genai`), `gemini-3.5-flash-lite`, `gemini-embedding-001` (768차원) |
| Vector 계산 | NumPy (Embedding은 SQLite에 저장) |
| 테스트 | pytest, FastAPI TestClient, httpx2 |
| 코드 검사 | Ruff |

Day 4에 MCP Python SDK v2(stdio)를 추가한다.

## 실행 방법

Windows PowerShell 기준이다. Python 3.14가 필요하다.

```powershell
# 1. 가상 환경 만들기 (3.14를 지정해서 실행)
py -V:3.14 -m venv .venv

# 2. 가상 환경 켜기
.venv\Scripts\Activate.ps1

# 3. 패키지 설치
pip install -r requirements.txt

# 4. 환경 변수 파일 만들기 (아래 "환경 변수" 참고해 값 채우기)
Copy-Item .env.example .env

# 5. seed data 넣기 (게시글 36개, 댓글 90개)
python -m scripts.seed

# 6. RAG Index 만들기 (Gemini Embedding API 호출)
python -m scripts.build_index

# 7. 서버 실행
uvicorn app.main:app --reload
```

### 환경 변수

리포 최상위의 `.env`에 적는다. `.env`는 Git에 포함되지 않으며, `.env.example`이 항목 목록이다.

| 변수 | 값 | 설명 |
|---|---|---|
| `GEMINI_API_KEY` | 발급받은 Key | [Google AI Studio](https://aistudio.google.com/apikey)에서 발급 |
| `GEMINI_CHAT_MODEL` | `gemini-3.5-flash-lite` | 텍스트 생성 모델 ID |
| `GEMINI_EMBED_MODEL` | `gemini-embedding-001` | Embedding 모델 ID (`.env.example`에 기본값 있음) |

- 값이 비어 있으면 Gemini를 호출하는 시점에 어떤 변수가 비었는지 오류로 알려 준다.
- 사용할 수 있는 모델 ID는 `python -m scripts.check_llm`으로 확인한다. 이 명령은 `GEMINI_CHAT_MODEL`이 채워져 있으면 짧은 생성 테스트도 실행한다.
- `.env` 값은 같은 이름의 Windows 환경 변수보다 우선한다.

### RAG Index 만들기

```powershell
python -m scripts.build_index
# 게시글 36개에서 Chunk 40개를 저장했습니다. (...\data\bulletin.db)
```

모든 Post를 RAG Document로 바꾸고 Chunk로 나눈 뒤, 각 Chunk의 Embedding을 만들어 `chunks` 테이블에 저장한다. 실행할 때마다 Index 전체를 새로 만든다.

- `scripts.seed`를 실행했거나 새 Post나 Comment를 작성했다면 다시 실행한다. 그전까지 새 글과 댓글은 Index에 반영되지 않는다.
- 한 요청에 Chunk를 최대 20개씩 담는다(Seed 기준 2회 요청).
- Embedding API 호출이 실패하면(사용량 한도 초과 등) 기존 Index는 그대로 남는다. 잠시 후 다시 실행하면 된다.

서버를 실행하면 아래 주소로 접속한다.

| 주소 | 설명 |
|---|---|
| http://127.0.0.1:8000/ | 게시판 화면 |
| http://127.0.0.1:8000/docs | API 문서 (FastAPI 자동 생성) |

문제가 생기면 먼저 아래를 확인한다.

- `Activate.ps1`이 스크립트 실행 정책 때문에 막히면 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`를 한 번 실행하거나, 명령 프롬프트(cmd)에서 `.venv\Scripts\activate.bat`을 사용한다.
- `python -m scripts.seed`는 기존 Post와 Comment를 모두 지우고 처음 상태로 되돌린다. 직접 작성한 글도 사라진다. RAG Index도 함께 지워지므로 `python -m scripts.build_index`를 다시 실행한다.
- DB 파일(`data/bulletin.db`)은 처음 실행할 때 생성되며 Git에는 포함되지 않는다.

### 테스트 실행

```powershell
pytest
ruff check
ruff format --check
```

게시판 테스트는 FastAPI TestClient로 API를 호출해 상태 코드와 응답 JSON을 검증한다. 테스트마다 임시 DB 파일을 쓰므로 실제 `data/bulletin.db`는 바뀌지 않는다.

RAG 테스트는 RAG Document 변환, Chunk 분할, RAG Index 저장을 검증한다. 실제 Gemini API는 호출하지 않는다. API를 호출하는 Client만 가짜로 바꾸고, 응답 검증·정규화·저장은 실제 코드로 실행한다.

## 폴더 구조

```text
w16-AI-bulletin/
├── app/
│   ├── main.py          FastAPI 앱, 라우트, 입력 검증, 정적 파일 서빙
│   ├── db.py            DB 연결, SQL 함수, Tag 정규화 (FastAPI에 의존하지 않음)
│   ├── llm.py           Gemini Client, 텍스트 생성, Embedding 생성·검증·정규화
│   ├── rag.py           RAG Document 변환, Chunk 분할, RAG Index 생성
│   ├── schema.sql       테이블 정의
│   └── static/          화면별 HTML, JS와 공통 JS, CSS
├── scripts/
│   ├── seed.py          DB 초기화와 seed data 적재
│   ├── build_index.py   RAG Index 전체 재생성
│   └── check_llm.py     Gemini 모델 ID 확인과 생성 테스트
├── data/seed_posts.json seed 원본
├── tests/               API 테스트, RAG 테스트
├── docs/                PRD, ADR (설계 결정 기록)
└── GLOSSARY.md          용어 정의
```

`db.py`와 `llm.py`가 FastAPI에 의존하지 않는 이유는 Web API, seed script, RAG Index 생성, 이후의 MCP server와 Agent가 같은 함수를 재사용하기 위해서다.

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

테이블은 게시판용 `posts`, `comments`, `post_tags`와 RAG Index용 `chunks`, 모두 4개다.

- Post와 Comment는 저장 후 수정하거나 삭제하지 않는다. RAG Index 동기화를 단순하게 유지하기 위한 결정이다. 새 Post나 Comment는 Index를 수동으로 다시 만들 때 반영된다. ([ADR-0001](docs/adr/0001-post-comment-append-only.md))
- Tag는 별도 테이블 없이 `post_tags`에 소문자 문자열로 저장한다. ([ADR-0002](docs/adr/0002-tags-stored-as-strings-in-post-tags.md))
- Tag는 저장할 때 앞뒤 공백과 앞의 `#`을 지우고 소문자로 바꾼 뒤 중복을 뺀다. (`#RAG`와 `rag`는 같은 Tag)
- `chunks`는 Chunk 텍스트와 정규화한 768차원 Embedding(float32 BLOB)을 `post_id`로 원본 Post에 연결해 저장한다. 같은 Post의 같은 순번 Chunk는 한 번만 저장된다.

## 설계 문서

- [PRD](docs/PRD.md): 범위, 구조, API, 테스트 기준
- [ADR](docs/adr/): 주요 설계 결정과 이유
- [GLOSSARY](GLOSSARY.md): Post, Comment, Author, Tag, RAG Document, Chunk, RAG Index 용어
