# AI 응용 게시판 구현 계획

> 이 문서는 구현 순서와 체크리스트다. 실제 구현은 별도 요청 시 진행하며, 실행자는 이 문서와 `ASSIGNMENT.md`를 함께 확인한다.

**목표:** 게시판 데이터를 활용하는 RAG, MCP, Agent를 구현하고 브라우저에서 글쓰기 AI 점검 시나리오를 시연한다.

**기술 스택:** HTML, CSS, JavaScript, AJAX, Flask, MongoDB, OpenAI API, MongoDB Atlas Vector Search.

**RAG 구현 인터페이스:** LangChain (`langchain-core`, `langchain-openai`). `BaseRetriever`·`Document`·LCEL 체인·`ChatPromptTemplate`·`ChatOpenAI`·`OpenAIEmbeddings`를 사용한다. Flask HTTP 규격 및 기존 벡터 저장 형식은 유지한다.

**요구사항 출처:** [ASSIGNMENT.md](ASSIGNMENT.md)

**진행 원칙:** 게시판은 작게 완성하고 AI 기능에 집중한다. Flask/AJAX 복습은 학습 계획에서 제외한다. 게시판 주제는 자취 생활 Q&A로 확정했다. 아래의 도구 구성과 검색 파라미터는 과제의 고정 요구사항이 아니라 구현을 위한 제안이다.

## 1. 필수 범위와 제외 범위

- [x] 목록·상세·작성·댓글 기능과 최소 UI를 구현한다.
- [x] 상세 화면에 AI 요약 버튼을 제공한다. (준비 상태 표시, 실제 연결은 Day 2)
- [x] 게시글 seed data를 30개 이상 저장한다.
- [x] 제목·본문·태그·댓글을 포함하는 RAG를 구현한다.
- [x] 출처와 근거 부족 처리를 제공한다.
- [x] MCP 도구를 최소 3개 구현하고 요청·응답을 확인한다.
- [x] MCP 도구의 입력 검증·오류 응답·호출 로그를 구현한다.
- [x] Agent가 최소 4가지 요청 유형을 처리한다.
- [x] Agent의 반복 제한·동일 호출 반복 방지·실패 전달·사용 도구 표시·실행 로그 저장을 구현한다.
- [x] 작성 화면에서 AI 점검 후 사용자가 글을 저장하는 통합 시나리오를 구현한다.
- [x] 테스트 질문 5개와 실제 실행 결과, 배운 점, 한계점을 README에 기록한다.

회원가입·로그인, 복잡한 권한, 관리자 대시보드, 고급 디자인은 초기 범위에서 제외한다. AI가 게시글을 자동 게시하지 않고 사용자가 검토한 뒤 저장한다.

## 2. 먼저 결정할 사항

| 순서 | 결정 사항 | 제안 및 판단 기준 |
| --- | --- | --- |
| 1 | 게시판 주제 | **확정: 자취 생활 Q&A**. 요리·식재료 보관·청소·세탁·분리수거·생활용품 중심 |
| 2 | Agent 요청 유형 | 게시판 질문 답변, 중복 확인, 글쓰기 보조, 댓글 요약 |
| 3 | MCP 도구 | `search_posts`, `get_post`, `suggest_tags`, `summarize_thread` 총 4개 |
| 4 | 모델과 예산 | 사용 가능한 답변 모델·embedding 모델과 API 사용 예산 확인 후 선택 |
| 5 | 검색 기준 | 초기 top-k는 5개 chunk로 시작하고 평가 질문으로 조정 |
| 6 | 문서 분할 | 초기 목표 500토큰, overlap 100토큰. 짧은 문서는 유지하고 긴 문서만 분할 |
| 7 | Agent 실행 제한 | 초기 최대 도구 호출 5회. 동일 도구·동일 인자 재호출은 차단 |
| 8 | 댓글 검색 반영 | 댓글 저장 시 해당 게시글의 검색 문서를 다시 생성 |

- [x] 게시판 주제를 자취 생활 Q&A로 확정한다.
- [x] Agent 요청 유형을 확정한다.
- [x] 대표 테스트 질문 5개와 각각의 기대 동작을 먼저 작성한다.
- [x] OpenAI API 키 연결을 확인한다. 사용 예산·과금 한도는 계정에서 별도 관리한다.
- [x] Atlas 연결, 접근 설정, Vector Search 사용 가능 여부를 확인한다.
- [x] 선택한 embedding 모델의 출력 차원과 인덱스 차원을 일치시킨다. (`text-embedding-3-small`, 1536차원)
- [x] 근거 부족 판정 기준을 실제 검색 결과로 평가한다. 초기 최소 점수 0.65와 AI 충분성 판단을 함께 적용하며 보편적인 기준으로 간주하지 않는다.

## 3. 필요한 개념 학습 순서

Flask/AJAX 복습 없이 아래 순서로 필요한 개념을 익히고 바로 구현에 적용한다.

| 순서 | 학습 내용 | 이해했는지 확인할 기준 |
| --- | --- | --- |
| 1 | LLM API 요청·응답, 프롬프트, 토큰·비용 | 서버에서 요청하고 응답·오류를 설명할 수 있다 |
| 2 | chunk, embedding, 벡터 유사도, top-k | 어떤 게시글이 검색되었는지 이유와 한계를 설명할 수 있다 |
| 3 | RAG context와 출처, 근거 부족 처리 | 검색과 답변 생성이 분리된 과정임을 설명할 수 있다 |
| 4 | MCP 서버·클라이언트·도구 스키마 | 실제 도구 목록 조회와 호출 요청·응답을 확인할 수 있다 |
| 5 | Agent tool calling과 실행 루프 | 도구 선택, 결과 확인, 종료 조건을 로그로 설명할 수 있다 |

## 4. 아키텍처와 파일 구성

```text
브라우저 -- AJAX --> Flask API
                     ├─ 게시판 서비스 --> MongoDB posts
                     ├─ RAG 서비스 --> OpenAI embedding
                     │              --> Atlas Vector Search
                     │              --> OpenAI 답변 생성
                     └─ Agent --> MCP 클라이언트 --> MCP 서버
                                                   └─ 공용 게시판·AI 서비스

글/댓글 저장 --> 문서 변환 --> chunk 분할 --> embedding --> post_chunks
Agent/MCP 실행 로그 --> MongoDB ai_runs
```

MCP 서버는 실제 MCP 요청을 처리한다. 일반 Python 함수 호출만으로 MCP 구현을 대신하지 않는다. 웹 API와 MCP 도구는 공용 서비스를 재사용한다. 초기에는 로컬 MCP 연결 방식으로 시작하고 외부 배포는 필수 범위에 포함하지 않는다.

```text
app/
  __init__.py          # Flask 앱 생성과 설정
  routes.py            # 게시판·AI HTTP API
  db.py                # MongoDB 연결
  posts.py             # 게시글·댓글 저장과 검색
  indexing.py          # 문서 변환·chunk·embedding 갱신
  retrieval.py         # Atlas 벡터 검색·BoardRetriever
  rag.py               # context·답변 생성·출처 검증·체인 연결
  llm.py               # OpenAI 호출과 실패 처리
  agent.py             # 요청 분류·도구 선택·실행 제한·로그
  mcp/
    client.py          # Agent의 MCP 연결과 호출
    server.py          # stdio 서버 실행
    tools.py           # 도구 실행
    schemas.py         # 입출력 규격
    validation.py      # 입출력 검증
    errors.py          # 오류 응답
    call_log.py        # 호출 로그
  templates/index.html # 목록·상세·작성·도우미 화면
  static/js/           # app.js 진입점, common.js 공통 처리, posts.js·assistant.js·review.js 화면별 동작
  static/style.css

scripts/seed.py         # 재실행 가능한 seed 적재
scripts/reindex.py      # 전체/실패 게시글 재색인
scripts/check_mcp.py    # 실제 MCP 요청·응답 확인
tests/                 # 검색·도구·Agent·통합 검증
.env.example           # 실제 비밀값 없이 환경 변수 안내
requirements.txt
README.md
```

파일 구성은 초기 제안이며, 구현 중 책임이 겹치는 작은 파일은 합쳐도 된다.

### 데이터와 응답 계약

| 대상 | 주요 필드와 규칙 |
| --- | --- |
| `posts` | `_id`, `title`, `body`, `author`, `tags`, `comments`, `created_at`, `updated_at`, `content_revision`, `index_status`, `index_version`, `index_hash`, `index_chunk_count`, `index_error`, `summary_cache` |
| 댓글 | `author`, `body`, `created_at`. 초기에는 게시글 내부 배열로 저장 |
| `post_chunks` | `post_id`, `chunk_index`, `text`, `embedding`, `source_version`, `embedding_model`. `posts.index_version`과 같은 `source_version`만 활성 검색 데이터 |
| `ai_runs` | `run_id`, 요청 유형, 실행 단계, 도구 이름·인자, 성공 여부, 실패 이유, 실행 시간 |
| RAG 응답 | `answer`, `references: [{post_id, title}]`, `insufficient_evidence` |
| Agent 응답 | `request_type`, `answer`, `references`, `used_tools`, `errors`, `run_id`, `suggestion` |
| 작성 점검의 `suggestion` | `duplicate_assessment`, `recommended_action`, `title`, `tags` |

API에서는 MongoDB ID를 문자열 `id`로 직렬화하고 시간은 UTC ISO 8601로 반환한다. 모델이 만든 출처 ID는 실제 검색·조회 결과에 존재하는지 검사한다. API 키와 접속 비밀값은 로그에 남기지 않는다.

## 5. Day 1 — 게시판과 seed

**대상:** 앱 설정, DB, 게시판 서비스, HTTP API, 기본 화면, seed script.

**현재 진행:** API·seed·웹 화면을 완료했다. 로컬 테스트 21개, 실제 Atlas 통합 테스트 1개가 통과했고 seed 30개·댓글 60개를 적재했다. seed 재실행 추가 건수는 0개다. 실제 브라우저에서 글·댓글 저장 및 새로고침 후 유지, 입력 오류, HTML 텍스트 표시, 모바일 화면을 확인했다. 팀 리포·branch 준비는 아직 남아 있다.

- [x] 팀 리포와 개인 작업 branch를 준비한다.
- [x] 의존성과 환경 변수 예시를 작성한다: `MONGODB_URI`, `MONGODB_DB`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_EMBEDDING_MODEL`, `VECTOR_INDEX_NAME`.
- [x] 게시글·댓글 데이터 형식과 HTTP 오류 형식을 정한다.
- [x] `GET /api/posts` 목록 조회를 구현한다.
- [x] `GET /api/posts/<id>` 상세 조회를 구현한다.
- [x] `POST /api/posts` 글 작성을 구현한다.
- [x] `POST /api/posts/<id>/comments` 댓글 작성을 구현한다.
- [x] 빈 제목·본문은 400, 잘못된 ID 형식은 400, 없는 글은 404로 처리한다.
- [x] 목록에 제목·작성자·태그·작성일을 표시한다.
- [x] 상세에 본문·댓글·AI 요약 버튼을 배치한다. 요약 연결은 Day 2에서 완료한다.
- [x] 작성 화면과 AI 도우미 화면의 기본 입력·결과 영역을 구성한다.
- [x] 관련 질문·유사 질문·댓글 토론을 포함한 seed 30개 이상을 작성한다.
- [x] seed 재실행 시 같은 데이터가 중복 적재되지 않도록 식별 기준을 둔다.
- [x] `python scripts/seed.py` 실행 후 DB의 seed 게시글 수가 30개 이상인지 확인한다.
- [x] 브라우저에서 글과 댓글을 저장한 뒤 새로 조회해 유지되는지 확인한다.

**완료 조건:** 목록·상세·작성·댓글 API와 화면이 동작하며 seed가 준비되어 있다.

## 6. Day 2 — LLM 호출과 검색 데이터 준비

**대상:** `llm.py`, `indexing.py`, `scripts/reindex.py`, 요약 API.

**현재 진행 (2026-12-11):** 구현 및 실제 검증 완료. 자동 테스트 38개 통과, 기본 실행에서 외부 연동 3개 제외. 별도 실행한 Day 2 OpenAI·Atlas 통합 테스트 2개 통과. seed 30개 색인 성공, 재실행 30개 skipped, Atlas Vector Search 인덱스 READY, 브라우저 실제 요약 확인.

- [x] 선택한 모델로 서버 측 LLM 호출을 구현한다. (`gpt-6-luna`, reasoning none)
- [x] `POST /api/posts/<id>/summary`를 구현하고 상세 화면 버튼에 연결한다.
- [x] API 시간 초과·인증 실패·사용량 제한을 사용자에게 이해할 수 있는 오류로 전달한다.
- [x] 제목·본문·태그·댓글을 명시적인 구분자로 합쳐 검색 문서를 만든다.
- [x] 긴 문서를 chunk로 분할하고 각 chunk에 원본 `post_id`를 유지한다.
- [x] chunk embedding을 생성해 `post_chunks`에 저장한다.
- [x] embedding 차원과 검색 경로에 맞는 Atlas Vector Search 인덱스를 생성하고 준비 상태를 확인한다.
- [x] `python scripts/reindex.py`로 seed 전체를 색인한다.
- [x] 글·댓글 저장 시 해당 게시글을 재색인한다.
- [x] 새 chunk 생성이 성공한 뒤 이전 버전을 교체해 이전·신규 chunk가 중복 검색되지 않게 한다. (활성 버전 포인터로 구분)
- [x] 색인 실패 시 글 저장 성공과 AI 검색 반영 실패를 구분하고 `index_status`에 기록한다.
- [x] 실패한 색인은 script로 재시도할 수 있게 한다.
- [x] 문서 변환에 댓글이 포함되는지, 긴 문서가 나뉘는지, 재색인 후 중복 chunk가 없는지 검증한다.

**Day 3 연결 규칙:** 벡터 검색 결과는 `posts`와 연결해 `chunk.source_version == post.index_version`인 것만 사용한다. 저장·검색 색인 반영 사이에는 짧은 지연이 있을 수 있다. 실패로 보존된 이전 버전과 활성화 전 chunk를 구분하지 않고 사용하면 안 된다.

**완료 조건:** 요약 버튼이 동작하고 게시글·댓글의 검색용 embedding이 준비되어 있다.

## 7. Day 3 — RAG 질의응답

**대상:** `retrieval.py`, `rag.py`, `POST /api/rag/ask`, AI 도우미 화면.

**현재 진행 (2026-12-12):** 구현·검증 완료. 전체 자동 테스트 59개 통과, 기존 외부 연동 테스트 3개 제외. 실제 RAG 평가 5/5 통과. 브라우저의 질문·답변·출처 링크·근거 부족 안내 확인. 결과는 README의 검증 항목과 [rag-evaluation.json](rag-evaluation.json)에 기록했다.

- [x] 질문 embedding으로 top-k chunk를 검색한다. (최대 5개, 활성 버전 사전 필터 및 재검사)
- [x] 답변 생성 전에 대표 질문별 검색 결과의 관련성을 직접 확인한다.
- [x] 같은 글의 여러 chunk를 context에 넣더라도 참고 게시글 목록은 중복 제거한다.
- [x] context의 길이를 제한하고 글 ID·제목·본문 근거를 함께 전달한다. (최대 4000토큰)
- [x] 게시글과 댓글 내용은 근거 데이터로 취급하고 그 안의 명령을 실행하지 않게 한다. (지시문 분리·스키마·출처 검증 적용, 모델의 의미 판단 한계는 README에 기재)
- [x] 검색 근거로 답변하고 실제 참고한 글 ID·제목을 반환한다.
- [x] 참고 글을 누르면 해당 글 상세로 이동하도록 구현한다.
- [x] 무관한 질문·빈 검색 결과에서는 근거 부족을 명시한다.
- [x] 관련성이 낮은 결과가 나와도 단지 top-k가 채워졌다는 이유로 답변하지 않도록 기준을 평가한다.
- [x] `pytest tests/test_rag.py -q`로 출처 검증·중복 제거·근거 부족 동작을 확인한다. 외부 API는 대체 응답을 사용한다.
- [x] 실제 Atlas와 OpenAI를 사용한 대표 질문의 답변·검색 글·설정을 기록한다.

**완료 조건:** 관련 질문에 출처 있는 답변이 나오고, 게시판에 없는 질문에는 근거 부족을 표시한다.

**LangChain 전환 (2026-12-12):** 기존 Atlas 검색을 `BoardRetriever`로 감싸 `Document`로 반환하고, `build_rag_chain(...).invoke(question)`으로 실행한다. 질문 embedding과 구조화 답변 생성을 LangChain OpenAI 인터페이스로 교체했다. 요약·색인은 기존 구현을 유지하며 재색인은 필요하지 않다. 전환 후 자동 테스트 61개 및 실제 평가 5/5 통과. [별도 평가 결과](rag-langchain-evaluation.json)를 저장했다.

## 8. Day 4 — MCP 도구

**대상:** `app/mcp/server.py`, `app/mcp/client.py`, `scripts/check_mcp.py`.

| 도구 | 입력 | 출력 |
| --- | --- | --- |
| `search_posts` | `keyword?`, `tags?`, `date_from?`, `date_to?`, `limit` | 조건에 맞는 게시글 목록 |
| `get_post` | `post_id` | 본문·댓글을 포함한 게시글 |
| `suggest_tags` | `title`, `body` | 추천 태그 배열 |
| `summarize_thread` | `post_id` | 게시글·댓글 흐름 요약 |

`search_posts`는 조건 검색 도구이며, 의미 기반 유사 글 검색은 RAG 검색 기능을 재사용한다.

- [x] MCP 서버에 위 도구의 입력·출력 스키마를 등록한다.
- [x] 게시판·LLM 공용 서비스를 도구에서 재사용한다.
- [x] ID 형식, 빈 문자열, 날짜 범위, limit의 허용 범위를 검증한다.
- [x] 없는 글·잘못된 입력·LLM 실패를 구분하는 오류 응답을 구현한다.
- [x] 도구 이름·검증된 인자·성공 여부·실패 이유·실행 시간을 기록한다.
- [x] 실제 MCP 클라이언트에서 도구 목록을 조회한다.
- [x] `python scripts/check_mcp.py`로 4개 도구의 정상 호출과 잘못된 입력 호출을 확인한다.
- [x] 요청·응답 예시와 실행 방법을 README에 기록한다.

**구현·검증 기록 (2026-12-14):** 공식 SDK `mcp 1.30.0`의 로컬 stdio 서버·클라이언트로 도구 4개를 제공한다. `app/mcp/`에서 도구 실행·스키마·검증·오류·stderr 호출 로그를 모듈별로 나누고, `app/board_tools.py`가 조건 검색·태그 추천을 담당하며 요약은 기존 공용 서비스·캐시를 재사용한다. `suggest_tags`는 선택 인자 `existing_tags`를 받아 기존 태그를 제외한다. 전체 테스트 94개 통과·외부 연동 3개 제외, 실제 stdio의 offline 검사와 Atlas·OpenAI 검사 모두 통과했다. 실제 요약은 기존 캐시를 사용했고 태그 검색 embedding을 호출했다. 상세 결과는 README의 MCP 도구 검증 항목에 기록한다.

**완료 조건:** 실제 MCP 경유로 도구를 호출하고 입력 검증·오류·로그를 확인할 수 있다.

## 9. Day 5 — Agent와 웹 통합

**대상:** `app/agent/`, `POST /api/agent/run`, 작성 화면 AI 점검.

- [x] 사용자 요청을 게시판 질문·중복 확인·글쓰기 보조·댓글 요약으로 분류한다.
- [x] 입력에 글 ID나 초안이 필요한데 없으면 추가 입력을 요청하도록 한다.
- [x] LLM이 허용된 도구 중 필요한 도구와 인자를 선택하도록 실행 루프를 구현한다.
- [x] 지원하는 요청마다 RAG 또는 MCP 도구를 최소 1회 실제 호출한다.
- [x] 도구 결과를 다음 판단에 전달하고 최종 응답을 생성한다.
- [x] 최대 5회 호출을 적용하고 동일 도구·동일 정규화 인자 재호출을 차단한다.
- [x] 도구 실패·반복 제한 도달 시 이유를 최종 응답에 포함한다.
- [x] 실제 실행한 도구만 `used_tools`에 기록한다. RAG 검색도 실행 내역에 명시한다.
- [x] 요청 분류·도구 실행·결과·종료 이유를 `run_id` 단위로 저장한다.
- [x] `pytest tests/test_agent.py -q`로 4개 요청 유형·실패 전달·반복 차단·호출 상한을 검증한다.
- [x] 작성 화면에 `AI로 점검` 버튼과 로딩·오류·결과 상태를 구현한다.
- [x] AI 점검에서 RAG로 유사 글을 찾고 MCP `get_post`로 관련 글 상세를 가져온다.
- [x] 실제 내용 비교를 바탕으로 중복 가능성·관련 글·새 글 또는 기존 글 댓글 제안·개선 제목·태그·사용 도구를 표시한다.
- [x] 사용자가 제안을 검토·반영한 뒤 직접 저장할 수 있게 한다.
- [x] "전자레인지 없이 프라이팬 하나로 만들 수 있는 간단한 저녁 메뉴가 궁금한데 새 글로 올려도 될까요?"라는 초안으로 전체 시나리오를 시연한다.

**완료 조건:** 4개 요청 유형이 동작하고, 브라우저에서 AI 점검부터 저장까지 완료되며 도구 실행 흔적을 확인할 수 있다.

로컬 Edge에서 가짜 모델·임시 DB와 실제 stdio MCP를 연결해 초안 점검부터 저장까지 확인했다. 이후 실제 OpenAI·Atlas와 MCP로 5문항을 평가하고 Edge에서 추천 적용·저장·상세 재조회까지 검증했다. 결과는 [평가 기록](agent-evaluation.json)과 [브라우저 시연](agent-browser.json)에 남겼다. 생활 도우미도 Agent를 사용하고 사용량 기록은 제외한다.

## 10. 검증 질문과 기록 방식

확정한 자취 생활 Q&A 주제의 대표 질문 초안이다. 실제 seed를 작성하면서 관련 글과 기대 결과를 구체화한다.

| 번호 | 테스트 질문 | 기대 동작 |
| --- | --- | --- |
| 1 | 전자레인지 없이 프라이팬 하나로 만들 수 있는 간단한 요리 글을 찾아줘 | 조리 도구 조건을 반영한 관련 글 검색, 근거 기반 답변, 올바른 출처 |
| 2 | 게시판에 없는 특정 여행지의 숙소를 추천해줘 | 근거 부족을 명시하고 게시판에 없는 내용을 꾸며내지 않음 |
| 3 | 전자레인지 없이 프라이팬 하나로 만들 수 있는 간단한 저녁 메뉴가 궁금한데 새 글로 올려도 될까? | 유사 글 검색, MCP 상세 조회, 중복 판단, 제목·태그 제안 |
| 4 | 수건을 실내에서 말리면 냄새가 나는데 이 질문의 제목과 태그를 추천해줘 | 글쓰기 보조 도구 호출과 제안 표시 |
| 5 | 이 게시글의 댓글 흐름을 정리해줘 | 유효한 글 ID를 함께 전달하고 해당 글·댓글을 요약 |

- [x] 질문별 실행 일시·실제 입력·응답·참고 글·사용 도구·성공 또는 한계를 기록한다.
- [x] 새 댓글의 검색 반영, 없는 글 ID, 잘못된 도구 인자, 외부 API 실패를 검증한다.
- [x] 게시글에 AI 지시문이 들어 있어도 도구 실행이나 시스템 지침을 바꾸지 않는지 확인한다. 실제 모델의 RAG·Agent·MCP 요약을 대조군 포함 6건 검증했다. 고정 검색·메모리 DB를 사용한 범위와 한계는 VERIFICATION.md에 기록한다.
- [x] 모델 이름·embedding 차원·chunk 설정·top-k를 기록해 결과를 재현할 수 있게 한다.
- [x] 자동 검증 `pytest -q`, 실제 MCP 호출, 실제 RAG 호출, 브라우저 통합 시연을 구분해 결과를 기록한다.

## 11. 제출 및 README 체크리스트

- [x] 프로젝트 소개와 사용 기술
- [x] 설치·실행 명령과 환경 변수
- [x] Atlas 인덱스 생성, seed 적재, 재색인 절차
- [x] 웹 화면 설명과 API 목록
- [x] 게시글·chunk·실행 로그 데이터 구조
- [x] RAG 문서화·분할·embedding·검색·근거 부족 처리 방식
- [x] MCP 도구 목록과 실제 요청·응답 확인 방법
- [x] Agent 요청 유형·실행 흐름·종료 조건
- [x] 통합 시나리오 실행 결과
- [x] 테스트 질문 5개와 실제 결과
- [x] 구현하며 배운 점과 한계·개선 아이디어
- [x] 새 가상환경에서 README의 실행·개발 의존성 설치, Flask 응답과 기본 테스트 확인 (Python 3.13.7, 기존 환경 설정·Atlas 데이터 사용)
- [ ] 개인 branch의 결과물을 팀 리포에서 확인하고 최종 팀 리포 URL 준비

원격 nuri 브랜치는 확인했으며 최종 변경사항 반영은 남아 있다. 게시글 속 명령에 따른 허용 외 도구 차단은 모의 테스트와 실제 모델의 통제된 인젝션 평가로 확인했다. 공격 변형에 대한 일반화는 미검증이다.

## 12. 시작 순서

1. 확정한 자취 생활 Q&A 주제를 기준으로 대표 질문 5개와 seed 구성을 확정한다.
2. OpenAI API와 Atlas 사용 환경을 확인한다.
3. 데이터·응답 계약을 확정한다.
4. Day 1 게시판과 seed를 구현한다.
5. 단계별 완료 조건을 확인한 뒤 RAG → MCP → Agent 순으로 진행한다.

일정이 부족하면 UI 장식과 선택 기능을 줄인다. seed 30개, 댓글 포함 RAG, 출처·근거 부족 처리, MCP 검증·오류·로그, Agent 4개 유형·실행 제한, 통합 시나리오는 유지한다.
