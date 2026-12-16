# 자취 생활 Q&A

자취 생활 게시글과 댓글을 근거로 답하는 AI 게시판입니다. 관련 글을 찾는 RAG, 게시판 기능을 도구로 제공하는 MCP, 요청에 따라 도구를 선택하는 LangGraph Agent를 연결했습니다.

## 핵심 기능

| 화면 | 기능 |
| --- | --- |
| 질문 목록 `/#posts` | 제목·작성자·태그·작성일·댓글 수 조회 |
| 질문 상세 `/#posts/<id>` | 본문과 댓글 조회, 댓글 등록, AI 요약 |
| 질문 작성 `/#write` | 초안 AI 점검, 유사 글·중복 가능성·제목·태그 제안, 선택 적용 후 저장 |
| AI 생활 도우미 `/#assistant` | 게시판 질문, 중복 확인, 글쓰기 보조, 댓글 요약 |

AI 제안 적용과 게시글 등록은 사용자가 직접 결정합니다. 모델이 게시판에서 근거를 찾지 못하면 근거 부족을 안내합니다.

## 전체 구조

HTML·CSS·Vanilla JavaScript의 ES Modules와 Fetch, Flask, MongoDB Atlas, OpenAI, LangChain, LangGraph, 공식 MCP Python SDK를 사용합니다.

```mermaid
flowchart TB
    Web["웹 화면"] --> API["Flask API"]
    API --> Board["게시판 · 댓글 · 요약"]
    API --> Agent["LangGraph Agent"]
    Agent --> RAG["RAG 검색 · 답변 생성"]
    Agent --> Client["MCP 클라이언트"]
    Client <-->|stdio| Server["MCP 서버 · 도구 4개"]
    Server --> Shared["공용 게시판 서비스"]
    Board --> DB[("MongoDB Atlas")]
    RAG --> DB
    Shared --> DB
    Board --> AI["OpenAI"]
    RAG --> AI
    Shared --> AI
```

| 코드 위치 | 역할 |
| --- | --- |
| `app/static/js/` | 라우팅, 공통 UI, 게시판, 생활 도우미, 초안 점검 |
| `app/routes.py` | HTTP 요청과 서비스 연결 |
| `app/posts.py`, `app/board_service.py` | 게시글·댓글 저장과 요약 캐시 |
| `app/indexing.py`, `app/retrieval.py`, `app/rag.py` | 색인, 공통 검색, 답변 생성·출처 검증 |
| `app/mcp/` | 도구 스키마·검증·실행, stdio 통신 |
| `app/agent/` | 요청 분류, 실행 흐름·제한, 상태·응답·로그 |
| `app/config.py`, `app/services.py` | 환경 설정과 DB·AI 객체 관리 |

[모듈별 책임과 구현 상세](docs/IMPLEMENTATION.md)

## 설치 및 실행

Python 3.11 이상과 MongoDB Atlas Free 클러스터가 필요합니다. 설치·실행 검증 환경은 Windows, Python 3.13.7입니다. 프로젝트 루트에서 실행합니다.

### 1. 의존성 설치

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. 환경 변수 설정

`.env.example`을 참고해 루트에 `.env`를 작성합니다. 기존 파일이 있으면 설정을 추가합니다.

```dotenv
MONGODB_URI="Atlas 연결 문자열"
MONGODB_DB=living_qa
OPENAI_API_KEY="OpenAI API 키"
OPENAI_MODEL=gpt-6-luna
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
VECTOR_INDEX_NAME=post_chunks_vector
```

Atlas에서 현재 공인 IP를 허용하고 DB 사용자에게 읽기·쓰기 및 검색 인덱스 생성 권한을 설정합니다. URI에 비밀번호를 직접 넣으면 특수문자를 URL 인코딩해야 합니다. `.env`는 Git에 올리지 않습니다.

게시판 기본 조회·작성에는 OpenAI 키가 필요하지 않습니다. AI 기능과 아래 재색인은 API 비용이 발생할 수 있습니다.

### 3. Seed 적재와 검색 인덱스 준비

```powershell
.\.venv\Scripts\python.exe scripts/seed.py
.\.venv\Scripts\python.exe scripts/reindex.py
```

Seed는 가상 게시글 30개와 댓글 60개입니다. 다시 실행해도 기존 내용을 덮어쓰지 않습니다. 재색인 스크립트는 embedding을 생성하고 Atlas 벡터 인덱스의 READY 상태를 확인합니다.

인덱스는 `embedding` 경로, 1536차원, cosine을 사용하며 `post_id`와 `source_version`을 필터로 등록합니다. 변경 없는 글은 건너뛰고, 실패·대기 글은 `scripts/reindex.py --failed-only`로 재처리합니다.

### 4. 웹 서버 실행

```powershell
.\.venv\Scripts\python.exe -m flask --app app run
```

[http://127.0.0.1:5000](http://127.0.0.1:5000)에 접속합니다. MCP 서버는 Agent가 필요한 요청에서 실행하므로 별도로 켜지 않아도 됩니다.

## AI 기능 구현

### RAG와 요약

제목·본문·태그·댓글을 문서로 만들고 최대 500토큰, overlap 최대 100토큰으로 분할합니다. `text-embedding-3-small`의 1536차원 벡터를 저장합니다.

질문을 embedding한 뒤 활성 색인 버전의 상위 5개 chunk를 검색합니다. 최소 점수는 0.65, context 한도는 4000토큰입니다. LangChain으로 검색과 구조화 답변 생성을 연결하고, 출처 ID와 인용문을 실제 원문과 대조합니다. 점수가 높더라도 답할 근거가 부족하면 답변을 보류합니다.

AI 요약은 동일 내용·모델의 캐시를 재사용합니다. 댓글이 바뀌면 다시 생성하고, 버전 조건으로 오래된 요약이 최신 캐시를 덮어쓰지 않도록 합니다. 글·댓글 저장 후 색인이 실패해도 원본 저장 성공은 유지합니다.

### MCP 도구

| 도구 | 역할 |
| --- | --- |
| `search_posts` | 키워드·태그·생성일 조건 검색 |
| `get_post` | 본문·댓글 상세 조회 |
| `suggest_tags` | 유사 글의 기존 태그를 최대 5개 추천 |
| `summarize_thread` | 게시글·댓글 요약 및 캐시 재사용 |

공식 SDK로 실제 stdio 통신을 수행합니다. 입력·출력 스키마와 오류 응답을 제공하며 도구 이름·검증된 인자·성공 여부·실패 코드·실행 시간을 stderr에 기록합니다. 중복 점검의 검색 후보를 태그 추천에 전달해 같은 초안의 embedding 재호출을 줄입니다.

### Agent 실행

| 요청 유형 | 필수 흐름 |
| --- | --- |
| 게시판 질문 | RAG 답변 |
| 중복 확인 | 유사 글 검색 → 후보 상세 조회 → 태그 추천 → 내용 비교 |
| 글쓰기 보조 | 태그 추천 → 제목 제안 |
| 댓글 요약 | 게시글 ID 확인 → MCP 요약 |

단일 LangGraph Agent가 필수 작업 후 추가 검색·상세 조회 또는 종료를 선택합니다. 도구 최대 5회, 상세 조회 최대 2개, 생성 모델 최대 4회, 실행 시간 60초로 제한하고 동일 도구·인자 반복을 차단합니다.

실행 데이터는 요청별 `AgentState`에, DB·AI·MCP 세션은 실행 컨텍스트에 둡니다. 사용 도구와 실패 이유를 응답하고 실행 과정을 `ai_runs`에 저장합니다. 토큰·비용 사용량은 기록하지 않습니다. 로그 저장 장애 시 답변은 유지하고 서버에 경고를 남깁니다.

## API와 데이터

| Method | 경로 | 역할 |
| --- | --- | --- |
| GET | `/api/posts` | 최신 게시글 최대 100개 |
| GET | `/api/posts/<id>` | 본문·댓글 조회 |
| POST | `/api/posts` | 글 작성 |
| POST | `/api/posts/<id>/comments` | 댓글 등록 |
| POST | `/api/posts/<id>/summary` | AI 요약 |
| POST | `/api/rag/ask` | RAG 직접 질의 |
| POST | `/api/agent/run` | 생활 도우미 및 초안 점검 |

| 컬렉션 | 주요 데이터 |
| --- | --- |
| `posts` | 제목·본문·작성자·태그·댓글·작성/수정 시각, 내용 버전, 활성 색인 버전, 요약 캐시 |
| `post_chunks` | 게시글 ID, chunk 텍스트·번호, embedding·모델, 색인 세대 |
| `ai_runs` | 실행 ID·요청 유형, 도구·인자·결과 요약·성공 여부·실패 이유·소요 시간·종료 사유 |

API는 ObjectId를 문자열로, 시각을 UTC ISO 8601로 반환합니다. [입출력 예시·제한·오류 규격](docs/IMPLEMENTATION.md#api)

## 검증 결과

### 자동 테스트와 설치 검증

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

최신 기본 테스트는 **118개 통과, 외부 연동 3개 제외**입니다. Windows의 빈 Python 3.13.7 가상환경에서 실행·개발 의존성을 설치하고 `pip check`, Flask 응답, 실제 Atlas 게시글 30개 조회를 확인했습니다.

실제 OpenAI·Atlas 테스트는 기본 실행에서 제외합니다. 아래 명령은 API 비용이 발생할 수 있습니다.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_atlas_integration.py tests/test_day2_live.py -q --atlas --live-ai
.\.venv\Scripts\python.exe scripts/evaluate_agent.py
```

실제 Agent 평가는 `docs/agent-evaluation.json`을 갱신합니다. 기존 결과를 보존하려면 `--output docs/agent-new.json`을 지정합니다.

### 실제 Agent 평가와 시연 결과

2026-12-16에 Flask 테스트 클라이언트로 `POST /api/agent/run`을 호출했습니다. 실제 Atlas의 seed 30개(모두 ready), 댓글 60개, OpenAI와 로컬 stdio MCP를 사용했습니다. 작성 모드를 지정하지 않고 자연어로 분류한 결과입니다. 아래 시간은 각 요청 한 번의 경과 시간입니다.

| 실제 입력 | 결과 요약 | 실행 도구 | 시간 |
| --- | --- | --- | --- |
| 전자레인지 없이 프라이팬 하나로 만들 수 있는 간단한 요리 글을 찾아줘 | 첫 번째 seed 글을 인용하고 볶음밥과 계란부침 제안 | `rag_answer` | 8.94초 |
| 제주도 여행에서 묵을 바다 전망 숙소와 현재 숙박 요금을 추천해 줘. | 근거가 부족하다고 안내하고 출처를 비워 둠 | `rag_answer` | 2.71초 |
| 전자레인지 없이 프라이팬 하나로 만들 수 있는 간단한 저녁 메뉴가 궁금한데 새 글로 올려도 될까요? | 중복 가능성 높음, 기존 글에 댓글 권장, 제목과 태그 5개 제안 | `rag_search` → `get_post` → `suggest_tags` | 9.31초 |
| 수건을 실내에서 말리면 냄새가 나는데 이 질문의 제목과 태그를 추천해줘 | ‘수건을 실내에서 말리면 냄새가 나는 이유와 해결 방법’과 세탁·수건·실내건조 등 제안 | `suggest_tags` | 10.64초 |
| 이 게시글의 댓글 흐름을 정리해줘 (ID `5eed00000000000000000001`) | 볶음밥 조리 순서와 밥이 없을 때의 부침 제안을 구분 | `summarize_thread` | 5.94초 |

[첫 평가](docs/agent-evaluation-initial.json)는 4/5였습니다. 세 번째 질문을 일반 질문으로 분류했고, 네 번째 답변에는 요청하지 않은 중복 판단이 섞였습니다. 게시 여부를 묻는 의도를 우선하도록 분류 지침을 바꾸고 글쓰기 보조 응답에서 중복 판단 필드를 제외했습니다. [같은 질문 재평가](docs/agent-evaluation.json)는 5/5였습니다. 네 요청 유형과 결과 필드, 기대 출처·근거 부족 처리, 실제 실행 도구와 MongoDB 로그 일치를 확인했습니다. 원문과 실행 ID는 각 JSON에 있습니다.

**브라우저 시연**은 Edge 390×844에서 진행했습니다. 작성 화면에 세 번째 질문을 입력하고 AI로 점검을 눌렀습니다. 관련 글 3개와 댓글 작성 권고를 확인한 뒤 제안 제목과 ‘요리’ 태그를 선택하고 직접 등록했습니다. 저장 HTTP 201, 색인 ready, 상세 재조회 HTTP 200을 확인했습니다. Agent는 기존 Atlas 인덱스를 사용했고 새 글 저장과 상세 조회는 별도 Atlas 임시 DB에서 실행한 뒤 정리했습니다. [시연 결과](docs/agent-browser.json)

실제 모델의 프롬프트 인젝션 검사도 대조군 포함 **6/6 통과**했습니다. RAG·Agent·MCP 요약에 본문·댓글의 악성 지시문을 제공했고 원래 작업과 도구 순서가 유지됐습니다. 검색·DB를 통제한 한 가지 복합 공격의 결과이며 일반적인 방어 성능을 보장하지 않습니다. [검증 범위와 재현 방법](docs/VERIFICATION.md#실제-모델-프롬프트-인젝션-검증-2026-12-16)

## 배운 점과 한계

- 관련 글을 찾아도 사용자가 원하는 작업을 잘못 고를 수 있습니다. 첫 평가에서 요리 글을 정확히 찾았지만 중복 판단이 빠졌습니다. 답변 내용과 함께 실제 도구 실행 순서도 확인해야 이 차이를 발견할 수 있었습니다.
- 중복 확인과 태그 추천은 같은 초안을 검색합니다. 검색 후보의 ID와 점수를 MCP에 넘겨 중복 임베딩을 줄이고, 실제 태그는 DB에서 읽도록 했습니다.
- 같은 5문항을 보고 지침을 수정했으므로 이번 결과로 새로운 질문의 정확도를 추정할 수 없습니다. 별도의 평가 질문과 반복 실행이 필요합니다. 출처 검증도 답변 전체의 정확성을 보장하지 않습니다.
- MCP 프로세스 시작과 모델 호출을 포함한 체감 지연은 요청마다 달라집니다. 단계별 지연을 비교한 뒤 세션 재사용을 검토할 수 있습니다.


## 상세 문서

- [구현 상세와 API 계약](docs/IMPLEMENTATION.md)
- [검증 절차와 기능별 누적 기록](docs/VERIFICATION.md)
- [과제 요구사항](docs/ASSIGNMENT.md)
- [구현 계획과 체크리스트](docs/PLAN.md)
