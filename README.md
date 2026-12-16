# AI 게시판 도우미

크래프톤 정글 Week 16 개인 과제. 학습 게시판을 만들고, 그 게시판 데이터를 활용하는 AI 도우미(RAG, MCP, Agent)를 붙인다.

게시판은 AI 기능의 데이터 원천이 되도록 단순하게 만들었다. 목표는 게시판 자체가 아니라 RAG, MCP, Agent의 원리를 이해하고 직접 구현하는 것이다.

## 진행 상황

| 단계 | 내용 | 상태 |
|---|---|---|
| Day 1 | 게시판 웹앱 (목록, 상세, 작성, 댓글, Tag 필터) | 구현 완료 |
| Day 2 | Gemini API 연결, Post를 RAG Document와 Chunk로 변환, Embedding 생성·저장 | 구현 완료 |
| Day 3 | RAG 질의응답과 AI 도우미 화면 | 구현 완료 |
| Day 4 | MCP Server와 Tool 3개 (`get_post`, `detect_duplicate`, `suggest_tags`) | 구현 완료 |
| Day 5 | Agent와 통합 시나리오 | 예정 |

## 시스템 전체 구조

```mermaid
flowchart LR
    Browser["브라우저<br/>목록 · 상세 · 작성 · AI 도우미"] --> API["FastAPI"]
    API --> DB["app/db.py"]
    API -->|/api/rag/ask| RAG
    CLI["scripts/build_index.py"] --> RAG["app/rag.py"]
    RAG --> DB
    RAG --> LLM["app/llm.py"]
    LLM --> Gemini["Gemini API"]
    MCPClient["MCP Client<br/>scripts/check_mcp.py · (Day 5) Agent"] <-->|stdio| MCP["app/mcp_server.py<br/>(별도 프로세스)"]
    MCP --> DB
    MCP -->|"rag.search()"| RAG
    DB --> SQLite[("SQLite<br/>posts · comments · post_tags · chunks")]
```

브라우저에서 글이나 댓글을 저장하면 FastAPI가 게시판 테이블에 반영한다. RAG Index는 `scripts/build_index.py`가 별도로 만들어 같은 DB의 `chunks` 테이블에 저장한다. AI 도우미에서 질문하면 `rag.py`가 이 Index를 검색하고 Gemini로 답변을 만든다. MCP Server는 FastAPI와 별도 프로세스로 실행되고, 같은 `db.py`와 `rag.search()`를 써서 게시판 기능을 Tool로 내놓는다.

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

### Day 3. RAG 질의응답과 AI 도우미

AI 도우미 화면(`assistant.html`)에서 질문하면 게시판 글을 근거로 답하고, 답변이 근거로 쓴 Post(참고 게시글)를 링크로 보여 준다.

```text
질문
  ↓ Gemini Embedding (RETRIEVAL_QUERY)
질문 Vector와 Chunk 40개의 내적 = Cosine Similarity
  ↓ 상위 3개 → Score 0.60 미만 제거
  ├─ 남은 Chunk 없음 → 생성 호출 없이 "근거를 찾지 못했어요"
  ↓
질문 + Context(Post 번호 + Chunk 텍스트) → Gemini 생성 (JSON 형식 지정)
  ↓ {"answer", "source_ids", "insufficient_evidence"}
source_ids가 Context에 넣은 Post인지 확인, 제목은 DB에서
  ↓
답변 + 참고 게시글 + 근거 부족 여부
```

| 설계 | 선택 이유 |
|---|---|
| Top-3 | 측정에서 정답 Post가 2위인 질문이 있었고, 4~5위는 대부분 무관했다 |
| Threshold 0.60 | 무관한 질문을 코드에서 막고 생성 호출을 아끼기 위해. 질문 37개로 재검증했을 때 관련 질문 23개는 모두 통과했고, 무관 질문 14개 중 13개가 막혔다 |
| LLM이 근거 충분성 판단 | 주제는 맞지만 답할 정보가 없는 질문은 Score로 구분할 수 없어서 |
| Structured Output | LLM이 근거로 쓴 Post와 근거 부족 판단을 코드가 읽기 위해. 검색만 됐고 답변에 쓰이지 않은 글은 참고 게시글로 보여 주지 않는다 |
| 오류와 근거 부족 구분 | 근거 부족은 200 정상 응답. LLM 출력 오류와 Gemini 호출 실패는 502, Index 문제는 503 |
| `search()`와 `answer()` 분리 | 검색만 필요한 중복 탐지(Day 4~5)에서 다른 기준으로 재사용하기 위해 |

### Day 4. MCP Tool

게시판 기능을 MCP Tool 3개로 내놓는다. MCP Client(Day 4는 확인 스크립트, Day 5는 Agent)가 `app/mcp_server.py`를 자식 프로세스로 띄우고 stdin/stdout으로 JSON-RPC 메시지를 주고받는다.

| Tool | 입력 | 결과 | 쓰는 기능 |
|---|---|---|---|
| `get_post` | `post_id` | Post 본문, Tag, Comment | `db.get_post()` |
| `detect_duplicate` | Draft (`title` 선택, `body`) | 의미가 가까운 기존 Post 최대 5개 (`id`, `title`, `score`) | `rag.search()` + Post별 최고 Score |
| `suggest_tags` | Draft | 유사 Post 3개의 기존 Tag 최대 5개 (`name`, `post_ids`) | `rag.search()` + Tag별 Score 합 |

```text
Draft (제목 + 본문)
  ↓ RAG Document 형식으로 합치고 앞 2,000자만 (Embedding 입력 한도 2,048 Token)
rag.search(k=None) → 전체 Chunk의 Score
  ↓ Post별 최고 Score (같은 Post의 Chunk는 한 번만)
  ├─ detect_duplicate: Score 0.60 이상, 상위 5개
  └─ suggest_tags:     Score 0.60 이상, 상위 3개 → Tag별 Score 합 → 상위 5개
```

| 설계 | 선택 이유 |
|---|---|
| Tool 안에서 생성형 LLM을 부르지 않음 | Agent가 이미 LLM으로 판단·생성한다. 요약, 개선 제목, 중복 판단은 Agent가 맡는다 ([ADR-0003](docs/adr/0003-mcp-tools-delegate-generation-to-agent.md)) |
| 중복 판정 없이 후보만 반환 | 의미가 가까운 것(Similarity)과 같은 질문인 것(Duplication)은 다르다. `score`는 중복 확률이 아니다 |
| Post별 최고 Score | 긴 Post의 일부만 같은 질문을 다뤄도 찾기 위해. 평균은 관련 없는 Chunk가 깎고, 합계는 Chunk 수가 많을수록 유리하다 |
| 0.60 / 5개 / 3개 | Draft 11개로 측정한 초기값. 짧은 Draft의 기대 Post는 모두 포함됐고 무관한 Draft는 0개였다 |
| 검색용 텍스트 2,000자 | 한도를 넘는 입력은 오류 없이 뒤가 잘렸다. 직접 잘라 동작을 드러내고 응답의 `search_truncated`로 알린다 |
| `ToolError` | 예상한 실패(없는 Post, Index 문제, Embedding 실패)는 `is_error`와 이유를 Client에 전달한다. 후보 0개는 정상 응답이다 |
| 로그는 stderr | stdout은 MCP 메시지 통로다. Tool 안의 `print()`가 메시지에 섞이는 것을 Windows에서 확인했다 |

### Day 5. Agent (예정)

Agent가 요청을 판단해 필요한 RAG 또는 MCP Tool을 호출하고 결과를 정리한다. 중복 판단, 새 글/댓글 추천, 개선 제목, 최종 Tag 선택을 Agent가 맡는다.

## 통합 시나리오 (예정)

사용자가 문맥 교환 비용에 관한 글을 작성하다가 `AI로 점검`을 누른다. Agent는 RAG로 유사한 글을 찾고 MCP Tool로 관련 글과 댓글을 조회한다. 사용자는 중복 가능성, 참고 글, 추천 제목·Tag, 사용한 Tool을 확인한 뒤 새 글을 올릴지 기존 글에 댓글을 달지 결정한다. [PRD §10.6](docs/PRD.md#106-integration-scenario)

## 검증 및 실행 결과

| 검증 항목 | 결과 |
|---|---|
| pytest | 83개 통과 (게시판 21, RAG Index 11, RAG 질의응답 23, MCP 28) |
| Ruff | `ruff check`, `ruff format --check` 통과 |
| RAG Document | 36개 |
| 저장된 Chunk | 40개 |
| 저장된 Embedding | 768차원, 정규화 후 Vector 길이 약 1 |
| 실제 Gemini Embedding API | Day 2 Index 생성 시 호출 성공 |

### RAG 질의응답 테스트 질문

기본 Seed와 실제 Gemini API로 실행한 결과다. 생성 모델은 `gemini-3.5-flash-lite`다.

| 질문 | 검색 상위 3개 (Score) | 참고 게시글 | 근거 부족 | 결과 |
|---|---|---|---|---|
| 문맥 교환 비용이 왜 스레드가 더 싼가요? | #34 0.745, #3 0.672, #19 0.644 | #34 | 아니오 | 주소 공간 공유로 페이지 테이블·TLB를 유지한다고 답함 |
| TCP 연결에서 두 번만 메시지를 주고받으면 무엇이 문제인가요? | #11 0.710, #18 0.655, #30 0.600 | #11 | 아니오 | 댓글의 sequence number 확인 내용으로 답함 |
| 잠근 사람만 해제할 수 있는 동기화 도구는 무엇인가요? | #19 0.617, #22 0.611, #27 0.603 | #22 | 아니오 | 뮤텍스. 검색 1위 #19 대신 실제 근거 #22만 참고 게시글로 표시 |
| PintOS에서 lazy loading 중 같은 주소의 page fault가 계속 발생한 이유는? | #35 0.804, #35 0.740, #26 0.649 | #35 | 아니오 | 페이지 테이블 매핑 누락. 긴 글의 Chunk 2개가 검색됨 |
| priority donation에서 여러 lock을 잡고 있을 때 우선순위를 어떻게 복구하나요? | #27 0.745, #27 0.713, #27 0.691 | #27 | 아니오 | 같은 글의 Chunk 3개를 근거로 답함 |
| 이 게시판에서 문맥 교환 비용을 측정한 정확한 ns 수치는 얼마인가요? | #34 0.718, #27 0.625, #15 0.623 | 없음 | 예 | 수치를 만들지 않고 근거가 없다고 답함 |
| 서울에서 딸기 농장을 운영하려면 어떤 비료를 써야 하나요? | 0.541, 0.525, 0.505 | 없음 | 예 | 기준 미만, 생성 호출 없음 |
| 김치찌개 맛있게 끓이는 법 알려줘 | 0.558, 0.557, 0.548 | 없음 | 예 | 기준 미만, 생성 호출 없음 |

같은 평가에서 GPU 전력 측정값, React `useEffect` 질문도 기준 미만으로 생성 없이 근거 부족 처리됐다. 생성 6회 모두 지정한 JSON 형식으로 응답했다.

### MCP Tool 실행 결과

`python -m scripts.check_mcp`로 실제 stdio(자식 프로세스), 기본 Seed DB, 실제 Gemini Embedding API에 연결해 실행한 결과다. 입력은 LMS 통합 시나리오의 예시 Draft(제목 없음)다.

> 프로세스와 스레드 차이를 공부했는데 문맥 교환 비용이 아직 헷갈립니다. 이 질문을 게시판에 올려도 될까요?

| 호출 | 결과 |
|---|---|
| 연결 | Protocol 버전 `2026-07-28`, Tool 목록 `get_post`, `detect_duplicate`, `suggest_tags` |
| `detect_duplicate` | #34 문맥 교환 0.789, #3 프로세스와 스레드 0.741, #19 웹 프록시 회고 0.681, #22 뮤텍스와 세마포어 0.679, #27 priority donation 0.679. `search_truncated: false` |
| `get_post` (#34) | 제목, Tag `context-switch, process, thread`, Comment 3개 |
| `suggest_tags` | `thread`(#34, #3, #19), `process`(#34, #3), `context-switch`(#34), `os`(#3), `proxy`(#19) |
| `get_post` 없는 ID | `is_error: true`, "#99999 게시글을 찾을 수 없습니다." |
| `detect_duplicate` 공백 본문 | `is_error: true`, 입력 검증 실패 (`body` 최소 1자) |

- 1·2위는 같은 질문을 다룬 글이고, 3~5위는 관련 있지만 다른 질문이다. 이 중 무엇이 중복인지는 Day 5 Agent가 원문을 읽고 판단한다.
- `proxy`는 #19(웹 프록시 회고)에서 온 Tag라 이 Draft에는 맞지 않는다. 출처 Post를 함께 주는 이유다.
- Server 로그는 stderr로 나왔다. 예: `tool=detect_duplicate title_chars=0 body_chars=59 search_truncated=False results=5 outcome=ok 547ms`

Draft 11개로 기준값을 정한 측정은 [PRD §9.8](docs/PRD.md#98-유사-post-검색)에 있다. 다르게 쓴 중복 질문 4개는 모두 기대 Post가 1위(0.801~0.820)였고, 무관한 Draft 2개는 0.60을 넘는 후보가 없었다.

## 구현하며 배운 점

- Index를 만드는 과정과 질문으로 검색하는 과정을 나누면, 같은 게시판 데이터를 질문마다 다시 Embedding할 필요가 없다.
- 질문과 Chunk Vector의 길이를 모두 1로 맞추면 두 Vector의 내적으로 Cosine Similarity를 구할 수 있다.
- Embedding을 모두 만든 뒤에 DB를 바꾸면 API 호출 실패 시 기존 Index가 남는다. 기존 Chunk 삭제와 새 Chunk 저장을 하나의 Transaction으로 묶으면 저장 중 실패해도 이전 상태로 돌아갈 수 있다.
- 테스트에서 Gemini Client만 가짜로 바꾸면 실제 API를 호출하지 않고도 응답 검증, 정규화, DB 저장까지 확인할 수 있다.
- Top-k는 후보 수만 정한다. 무관한 질문에도 1~3위는 항상 있어서, "관련 있다"고 볼 절대 기준이 따로 필요하다. 실제로 측정해 보니 무관한 질문도 0.5 이상을 받아 Score를 확률처럼 읽으면 안 됐다.
- 관련성과 충분성은 다르다. ns 수치 질문은 관련 글을 0.718로 찾지만 그 글에 수치가 없다. Score는 관련성만 보므로 충분성은 LLM에게 판단시켰다.
- 검색된 글과 답변이 근거로 쓴 글은 다르다. 검색 1위가 무관한 글이어도 LLM이 실제 근거만 고르게 하면 출처 표시가 더 정확해진다.
- Structured Output을 쓰면 LLM의 판단(근거 부족 여부, 근거 글 번호)을 코드의 분기 조건으로 쓸 수 있다. 다만 SDK의 `parsed`는 검증 실패를 조용히 `None`으로 바꾸므로 응답 텍스트를 직접 검증했다.
- MCP Tool은 함수에 이름, 설명, 입력 Schema를 붙여 다른 프로세스가 찾고 부를 수 있게 만든 것이다. LLM이 없어도 Script가 Tool을 부를 수 있고, Day 5에서는 그 "무엇을 부를지"를 LLM이 정한다.
- Tool 함수의 type hint가 그대로 입력·출력 Schema가 된다. 반환 타입을 `dict`로 두면 구조화된 결과가 비고, TypedDict로 두어야 Client가 필드를 코드로 읽을 수 있었다.
- 예상한 실패는 `ToolError`로 던져야 이유가 Client까지 간다. 일반 예외는 "Error executing tool"만 전달되고 원인은 Server 로그에만 남는다.
- stdio에서 stdout은 메시지 통로라 `print()` 한 줄도 통신에 섞인다. 같은 이유로 테스트의 monkeypatch는 자식 프로세스에 전달되지 않아, 자동 테스트는 같은 프로세스 안의 Client로 하고 실제 stdio는 스크립트로 따로 확인했다.
- 의미가 가까운 것과 같은 질문인 것은 다르다. Chunk 단위 Top-k를 Post 단위 후보로 바꾸려면 전체를 받아 Post별로 묶어야 했다.
- 글자 수와 Token 수는 다르다. 한국어 5,000자는 Embedding 입력 한도를 넘고, 넘친 부분은 오류 없이 잘렸다.

## 한계점과 개선 아이디어

- 새 Post나 Comment는 Index를 다시 만들 때 반영된다. Comment만 추가해도 해당 Post의 RAG Document가 바뀐다.
- Chunk Size 500자와 Overlap 100자는 Seed 길이를 기준으로 정한 초기값이다. Day 3 평가에서는 문제가 보이지 않아 유지했다.
- 요청당 Chunk 수를 20개로 제한해도 Gemini API의 분당 Token 한도는 넘을 수 있다.
- Threshold 0.60은 현재 모델·Chunk 정책·Seed에서 질문 37개로 검증한 값이다. 무관한 "주식 투자" 질문(0.615)이 관련 질문 최저(0.611)보다 높아 Score만으로는 완벽히 나눌 수 없다. 이 질문은 LLM이 근거 부족으로 막았다. 평가 질문은 직접 만든 것이라 실제 사용자 질문과 다를 수 있고, 모델이나 Seed가 바뀌면 다시 측정해야 한다.
- 근거 부족 판단(`insufficient_evidence`)은 LLM의 자기 판단이라 틀릴 수 있다.
- 참고 게시글 검증은 "Context에 넣은 글인가"까지다. 답변 문장이 그 글로 실제 뒷받침되는지는 검증하지 않는다.
- System Instruction으로 게시글 안의 지시를 따르지 말라고 했지만, Prompt Injection을 완전히 막지는 못한다.
- MCP 검색 Tool의 0.60, 5개, 3개는 Draft 11개로 정한 초기값이다. 무관한 글도 0.60을 넘을 수 있어 최종 판단은 Agent에게 맡긴다.
- Draft 검색에는 앞 2,000자만 쓴다. 질문이 뒤에 있는 긴 Draft는 기대 Post를 놓쳤다(12위). 질문이 앞에 있어도 긴 배경 설명이 Embedding을 희석해 거의 모든 글이 0.60을 넘었다. Day 5에서 Agent가 핵심 질문만 뽑아 넘기는 방식을 검토한다.
- `suggest_tags`는 게시판에 없는 Tag를 추천하지 못하고, `회고`처럼 글 종류를 나타내는 Tag나 무관한 Tag(`proxy`)가 섞일 수 있다.
- 새 Post와 Comment는 Index를 다시 만들기 전까지 두 검색 Tool에서 보이지 않는다. `get_post`는 바로 보인다.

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
| MCP | MCP Python SDK v2 (`mcp==2.3.0`), stdio |
| 코드 검사 | Ruff |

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

# 6. RAG Index 만들기 (Gemini Embedding API 호출, AI 도우미에 필요)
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
| http://127.0.0.1:8000/assistant.html | AI 도우미 (RAG 질의응답) |
| http://127.0.0.1:8000/docs | API 문서 (FastAPI 자동 생성) |

문제가 생기면 먼저 아래를 확인한다.

- `Activate.ps1`이 스크립트 실행 정책 때문에 막히면 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`를 한 번 실행하거나, 명령 프롬프트(cmd)에서 `.venv\Scripts\activate.bat`을 사용한다.
- `python -m scripts.seed`는 기존 Post와 Comment를 모두 지우고 처음 상태로 되돌린다. 직접 작성한 글도 사라진다. RAG Index도 함께 지워지므로 `python -m scripts.build_index`를 다시 실행한다.
- DB 파일(`data/bulletin.db`)은 처음 실행할 때 생성되며 Git에는 포함되지 않는다.
- MCP Tool이 "RAG Index가 비어 있습니다" 오류를 반환하면 `python -m scripts.build_index`를 실행한다.
- AI 도우미가 503을 반환하면 RAG Index가 없거나 다른 Embedding 모델로 만들어진 것이다. `python -m scripts.build_index`를 실행한다.
- AI 도우미가 502 "AI 서비스 호출에 실패했습니다."를 반환하면 `.env` 값(특히 `GEMINI_CHAT_MODEL`)과 서버 콘솔의 오류를 확인한다.

### MCP Server 확인

```powershell
python -m scripts.check_mcp
```

MCP Client가 `python -m app.mcp_server`를 자식 프로세스로 띄워 Tool 목록을 조회하고 3개 Tool과 실패 경로(없는 ID, 빈 본문)를 호출한다. 실제 DB를 읽기만 하고, Embedding API를 2번 호출한다. Server 로그는 같은 터미널에 stderr로 보인다. 다른 MCP Client에 연결할 때도 실행 명령은 `python -m app.mcp_server`(작업 폴더는 리포 최상위)다.

### 테스트 실행

```powershell
pytest
ruff check
ruff format --check
```

게시판 테스트는 FastAPI TestClient로 API를 호출해 상태 코드와 응답 JSON을 검증한다. 테스트마다 임시 DB 파일을 쓰므로 실제 `data/bulletin.db`는 바뀌지 않는다.

RAG 테스트는 RAG Document 변환, Chunk 분할, RAG Index 저장(`test_rag.py`)과 검색, Threshold, 답변 형식 검증, 참고 게시글 검증, 오류 응답(`test_rag_ask.py`)을 검증한다. 실제 Gemini API는 호출하지 않는다. API를 호출하는 Client만 가짜로 바꾸고, 나머지는 실제 코드로 실행한다. 검색 순위를 검증하려고 방향이 서로 다른 가짜 Vector를 쓴다.

MCP 테스트(`test_mcp.py`)는 MCP Client를 같은 프로세스 안의 Server에 연결해 실제 MCP 메시지로 Tool을 호출한다. Tool 목록과 Schema, 입력 검증, Post별 최고 Score, Threshold와 반올림 순서, Tag 집계와 동점 순서, 오류 변환을 검증한다.

## 폴더 구조

```text
w16-AI-bulletin/
├── app/
│   ├── main.py          FastAPI 앱, 라우트, 입력 검증, 정적 파일 서빙
│   ├── db.py            DB 연결, SQL 함수, Tag 정규화 (FastAPI에 의존하지 않음)
│   ├── llm.py           Gemini Client, 텍스트 생성, Embedding 생성·검증·정규화
│   ├── rag.py           RAG Index 생성, 검색(search), 답변 생성(answer)
│   ├── mcp_server.py    MCP Server와 Tool 3개 (python -m app.mcp_server)
│   ├── schema.sql       테이블 정의
│   └── static/          화면별 HTML, JS와 공통 JS, CSS
├── scripts/
│   ├── seed.py          DB 초기화와 seed data 적재
│   ├── build_index.py   RAG Index 전체 재생성
│   ├── check_llm.py     Gemini 모델 ID 확인과 생성 테스트
│   └── check_mcp.py     MCP Server를 stdio로 띄워 Tool 호출 확인
├── data/seed_posts.json seed 원본
├── tests/               API 테스트, RAG 테스트, MCP 테스트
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
| POST | `/api/rag/ask` | 게시판 근거 질의응답 |

`/api/rag/ask` 요청과 응답:

```json
{"question": "잠근 사람만 해제할 수 있는 동기화 도구는 무엇인가요?"}
```

```json
{
  "answer": "뮤텍스는 소유권이 있어서 잠근 스레드만 해제할 수 있습니다.",
  "insufficient_evidence": false,
  "sources": [{"id": 22, "title": "뮤텍스와 세마포어, 언제 무엇을 쓰나요?"}]
}
```

입력 검증은 Pydantic으로 한다.

| 필드 | 규칙 |
|---|---|
| Post 제목 | 1~100자 |
| Post 본문 | 1~5,000자 |
| 작성자 | 1~30자 |
| Comment 본문 | 1~1,000자 |
| Tag | 정규화 후 최대 5개, 각 20자 이하 |
| 질문 | 1~500자 |

없는 Post는 404, 입력 검증 실패는 422를 반환한다. AI 도우미는 근거가 부족해도 200으로 답하고, Gemini 호출 실패나 잘못된 AI 응답은 502, RAG Index 문제는 503을 반환한다.

## 데이터 모델

테이블은 게시판용 `posts`, `comments`, `post_tags`와 RAG Index용 `chunks`, 모두 4개다.

- Post와 Comment는 저장 후 수정하거나 삭제하지 않는다. RAG Index 동기화를 단순하게 유지하기 위한 결정이다. 새 Post나 Comment는 Index를 수동으로 다시 만들 때 반영된다. ([ADR-0001](docs/adr/0001-post-comment-append-only.md))
- Tag는 별도 테이블 없이 `post_tags`에 소문자 문자열로 저장한다. ([ADR-0002](docs/adr/0002-tags-stored-as-strings-in-post-tags.md))
- Tag는 저장할 때 앞뒤 공백과 앞의 `#`을 지우고 소문자로 바꾼 뒤 중복을 뺀다. (`#RAG`와 `rag`는 같은 Tag)
- `chunks`는 Chunk 텍스트와 정규화한 768차원 Embedding(float32 BLOB)을 `post_id`로 원본 Post에 연결해 저장한다. 같은 Post의 같은 순번 Chunk는 한 번만 저장된다.

## 설계 문서

- [PRD](docs/PRD.md): 범위, 구조, API, 테스트 기준
- [ADR](docs/adr/): 주요 설계 결정과 이유
- [GLOSSARY](GLOSSARY.md): Post, Comment, Author, Tag, RAG Document, Chunk, RAG Index, Source(참고 게시글), Insufficient Evidence(근거 부족), Draft(초안), Similar Post(유사 게시글), Duplicate Post(중복 게시글) 용어
