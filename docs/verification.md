# 검증 기록

날짜별로 "무엇을 확인했고 숫자가 어떻게 나왔는지" 남긴다. 발표 자료로 그대로 쓸 수 있게 구체적으로 적는다.

## 2026-12-11 — Day 1 + seed

- 테스트 **39개 통과**.
- seed **34개** 적재 (LLM 30 + 수동 보강 4). 댓글 45개.
- 날짜 shift 확인: 최신 글이 오늘, 가장 오래된 글이 15일 전.
- 태그 정규화 확인: `?tag=RAG`로 6건 조회.
- **오류 발견**: seed 날짜 오타 `2326-08-18` → 그대로 적재하면 전체가 300년 전으로 밀림.
  연도 범위 검증(2000~2100) 테스트를 먼저 추가하고 수정.
- seed JSON 파싱 실패 2/8 배치 (문자열 안 제어문자) → `strict=False`로 완화.

## 2026-12-12 — Day 2 인덱싱

- 테스트 **62개 통과** (기존 39 + 신규 23).
- 인덱싱: 34글 + 44댓글 → **87청크** (post 43, comment 44).
- 임베딩: `bge-m3`, **1024차원**, L2 정규화. 전체 재인덱싱 **4.4초**.
- 검색 확인: "문맥 교환 비용이 왜 발생하나요?"

  | 점수 | 종류 | 글 |
  |---|---|---|
  | 0.756 | post | 문맥 교환 비용이 왜 발생하는지 모르겠어요 |
  | 0.713 | post | 프로세스, 스레드, 문맥 교환을 한 번에 정리 |
  | 0.623 | post | 문맥 교환 메커니즘을 깊이 있게 정리한 정리글 |

- **발견**: top-5에 같은 글의 청크 2개 포함 → Day 3에서 글 단위로 묶어 대표 청크 1개씩.
- **버그 수정**: `qwen3:8b` thinking이 토큰을 먼저 소모해 `max_tokens`가 작으면 빈 응답.
  `reasoning_effort="none"`으로 비활성화 (`LLM_NO_THINK=1`).

## 2026-12-12 — Day 3 RAG

- 테스트 **75개 통과** (Day 2까지 62 + 신규 13).
- 도메인 질문: "문맥 교환 비용이 왜 발생하나요?"
  - `mode=answer`, `max_score=0.756`, 출처 3개
  - 답변: "… TLB를 비우고 캐시 미스가 증가하는 부수 효과 … [참고 2]"
- 도메인 밖 질문: "오늘 점심 메뉴 추천해줘"
  - `max_score=0.454` → 임계값(0.35) 통과 → LLM 호출
  - 모델이 "게시판에서 근거를 찾지 못했습니다"라고 거절
  - **발견**: `mode`는 `answer`로 남고 관련 없는 출처가 붙음
  - **수정**: 답변에 `[참고 N]`이 없거나 거절 문구가 있으면 `mode=insufficient`, `sources=[]`로 정규화
  - 수정 후: `mode=insufficient`, 출처 0개
- 교훈: 유사도 임계값만으로 도메인 밖 질문을 완전히 거르지 못한다. 생성 후 근거 검증이 필요하다 ([ADR-0008](adr/0008-rag-answer-policy.md)).

### 임계값 보정과 구조화 출력 (2026-12-12)

- `eval/questions.json` 23문항(답 11, 관련 2, 무관 10), `scripts/eval_retrieval.py`로 평가
- answerable: hit@1 10/11, hit@3 11/11, 최저 점수 0.624
- unanswerable: 최고 점수 0.529
- threshold 0.55에서 false refusal 0, false answer 0 → `MIN_SIMILARITY` 0.35 → 0.55
- 구조화 출력(`{"status", "used_refs", "answer"}`) 도입, JSON 파싱 실패 시 `[참고 N]` 폴백
- 리랭커는 보류: hit@3 11/11이지만 top-3 오탐 1건
- 테스트 **115개 통과**

### 관련 글과 3단계 판정 (2026-12-12)

- 질문: "O(nlogn)인 알고리즘 알려줘"
  - 검색 top-1: `0.566 [comment] 시간복잡도 분석 실수 사례`
  - 처음엔 모델이 `answer`로 분류 → "Quick Sort는 평균 O(n log n)이지만 최악 O(n^2)"만 답함
  - 프롬프트에 "목록·비교·일반 지식을 요구하는데 참고에 없으면 partial"을 명시
  - 수정 후: `mode=partial`, `sources=2`, `related=3`
  - 답변: "게시판에는 직접 답이 없습니다. 참고 1에서 Quick Sort는 ..."
- API에 `related` 추가: 답을 못 해도 검색 상위 글을 보여준다.
- eval 23문항(답 11, 관련 2, 무관 10): answerable hit@3 11/11, related hit@3 2/2, unrelated 최고 0.529, 0.55에서 오류 0, 오탐 1건.
- 테스트 **115개 통과**.

### 동시성 (2026-12-12)

- SQLite **WAL 모드** + `busy_timeout` 10초 적용
- 8 writer(40글) + 8 reader(160회) 동시 요청: **0.24초, 에러 0**
- 쓰기는 여전히 직렬이다. 실제 병목은 LLM 큐(로컬 8B)와 스레드 점유.
- 테스트 **115개 통과**

### 하이브리드 검색 (2026-12-12)

- Dense(코사인) + BM25 + RRF 적용
- "시간 동기화 어떻게 해결해?"
  - 이전: 오탐 "디버깅의 시간 낭비"가 2위
  - 이후: 정답 "프로젝트 회고" 1위, 관련 "모바일 앱 배포" 2위, 오탐 3위
  - `sources`에서 오탐이 빠짐. `related`에는 남음.
- eval 23문항: answerable hit@1 10/11, hit@3 11/11, related 2/2, unrelated 최고 0.529, 0.55에서 오류 0, avoid 1건.
- 테스트 **115개 통과**
- → 같은 날 [ADR-0012](adr/0012-dense-only-ranking.md)에서 Dense 단일로 대체했다. 같은 23문항 지표는 동일했다.

### 답변 말투와 귀속 (2026-12-12)

- "시간 동기화" 답변의 "토큰 발급 시 UTC를 사용하는 방식으로 개선할 계획입니다"가 문제였다.
  - 출처 글(모바일 앱 배포 장애) 작성자의 계획인데, 답변이 자기 계획처럼 읽혔다.
  - 프롬프트에 말투 규칙을 넣었지만 로컬 8B가 지키지 않았다.
- `_attribute_voice()` 후처리 추가:
  - `할 계획입니다` → `할 계획이라고 합니다`
  - `할 계획이며` → `할 계획이라고 하며`
- 수정 후: "… 개선할 계획이라고 하며, … 필요하다고 합니다."
- 테스트 **115개 통과**

### 2콜 direct/case grading (2026-12-12)

- "시간 동기화" 답변에 로그인 장애 글의 "검토 중/개선할 계획"이 섞였다.
- `RAG_GRADE=auto`(로컬 on): 분류 콜 → `direct [1]`, `case [2,3]`
- 답변은 direct만: "NTP/UTC … 클라이언트 타임존 주의"
- `sources` 1 / `cases` 2 / `related` 3, 테스트 **115개 통과**
- 분류가 `"참고 1"` 문자열을 내서 숫자 파싱을 보강했고, 계획 표현은 case로 강등한다.
- 2콜 도입 후 `_attribute_voice` 후처리는 제거했다. 프롬프트 말투 규칙만 유지한다.

### 코드 점검 (2026-12-12)

- 빈 `answer` + `used_refs` → `insufficient`로 정규화
- 분류가 `{"direct": [], "case": []}`를 주면 direct 없음(partial)로 처리 (이전엔 전체 direct 폴백)
- `_strip_fences`를 `rag/text.py`로 공통화
- `seed.generate.strip_fences`도 `rag/text.strip_fences`를 쓰도록 통합 (중복 제거)
- `bm25.scores`의 미사용 `docs_tokens` 인자 제거
- `tests/test_rag.py`의 미사용 `pytest` import 제거
- `tests/test_rag_text.py`의 미사용 `config` import, `scripts/eval_retrieval.py`의 불필요한 `repo` import 제거
- 아키텍처 다이어그램에 grading 단계 추가
- 테스트 **115개 통과**

### 모듈 경계 정리 + 문서 검사 도구 (2026-12-12)

- `scripts/check_docs.py` 추가: 함수를 **`모듈.함수` 키**로 비교해 동명 함수를 구분하고, 상대 링크도 검사한다.
  - 이전 검사는 이름 집합이라 `main` 5개를 1개로 셌다.
  - 카탈로그 `app`·`repo`·`llm` 행에도 모듈 접두사를 붙여 형식을 통일했다.
  - `app.api_rag_ask()`의 낡은 "501 (Day 3)" 표기를 실제 동작(200 답변)으로 수정했다.
- `static/common.js`: 3개 HTML에 중복된 `esc()`를 하나로 모았다.
- `seed/generate.py`: 직접 `OpenAI` 클라이언트를 만들던 것을 `llm.chat()`으로 바꿔 LLM 단일 통로를 지켰다.
- `tests/test_boundaries.py`: `flask`·`sqlite3`·`openai` import를 각각 `app.py`·`repo.py`·`llm.py`로 제한하는 경계 테스트 추가
- 테스트 **115개 통과** (문서 검사 4 + seed gateway 1 + 경계 1 추가)

### 임계값 미달에도 related 유지 (2026-12-12)

- "O(nlogn)인 알고리즘 뭐가 있어?" → max_score 0.5311 < 0.55
- 이전: `mode=insufficient`, `related=[]` → 화면에 "정보 없음"만 표시
- 원인: 임계값 미달 조기 반환에서 `related`를 버렸다. README의 "답을 못 해도 related 표시"와 어긋남
- 수정: 검색 결과가 있으면 임계값과 무관하게 `related`를 만든다
- 결과: `mode=insufficient` + related 3개 (시간복잡도 분석 실수 사례 등)
- LLM 호출은 여전히 없음. 기존 테스트 2개를 강화해 회귀를 막는다

### Dense 단일 순위 + 근거/참고 분리 (2026-12-12)

- 답변 근거 판정은 Dense(0.55)인데 검색 순위는 RRF라 기준이 달랐다.
- 23문항 비교: hybrid와 dense-only가 hit@1 10/11, hit@3 11/11, related 2/2, unrelated 0.5289, avoid 1로 동일.
- 결정: `rag/bm25.py`, RRF, 토크나이저 제거. retriever는 Dense 코사인 단일.
- UI: `sources`(답변 근거)와 `related`(참고 게시글)를 두 섹션으로 분리. related는 sources를 제외.
- 테스트 6개 제거(bm25 4 + hybrid 2), dense 순위 1개 추가 → **110개 통과**
- 문서 검사 75개 OK
- 예: "O(nlogn)인 알고리즘 뭐가 있어?" → dense top-3가 점수 내림차순으로 related에 표시

### Day 4 — MCP Tool (2026-12-12)

- Tool 7개: `search_posts`, `get_post`, `detect_duplicate`, `suggest_title`, `suggest_tags`, `weekly_report`, `summarize_thread`
- 입력 검증: 필수·타입·문자열 길이·정수 범위·enum·알 수 없는 인자
- 구조화된 에러: `UNKNOWN_TOOL`, `INVALID_ARGUMENTS`, `POST_NOT_FOUND`, `LLM_BAD_OUTPUT`, `TOOL_FAILED`
- 호출 로그: deque(100) + stdout, `GET /api/tools/logs`
- `search_posts` "문맥 교환 비용" → 0.6805 / 0.6700 / 0.6030
- `search_posts` + `tag=os` → 3건 모두 os 태그 (사전 필터)
- `search_posts` + `days=7` → 7일 이내 글만
- `detect_duplicate` "문맥 교환 성능..." → max 0.8231, `is_duplicate=true`
- `suggest_title` 문맥 교환 글 → "문맥 교환 비용이 비싼 이유 정리" 등 3개
- `suggest_tags` RAG 글 → `rag, embedding, chunk, overlap, experiment`
- `weekly_report(days=7)` → `post_count`, `comment_count`, `top_tags`
- `summarize_thread(scope=all)` → 본문 + 댓글 요약
- AI 태그: 글 저장 시 `post_ai_tags` 생성, 표시 태그와 분리
- `search_posts`/`detect_duplicate` 설명에 서로의 용도가 아님을 명시 (Agent 선택 보조)
- 테스트 **157개 통과** (tool 34개 + AI 태그 6개 + 요약 범위 3개 추가)
- 문서 검사 109개 OK

### Day 4 설계 4번: registry/definitions 분리 (2026-12-12)

- `TOOLS` 스키마를 `tools/definitions.py`로 이동
- `registry.py` 331줄 → 200줄, `definitions.py` 147줄
- `SEARCH_TOOLS` / `WRITING_TOOLS` / `REPORT_TOOLS` 그룹 dict로 나눠 나중에 파일 분리하기 쉽게 함
- `registry.TOOLS` 공개 API 유지 (`is` identity 테스트)
- 테스트 **157개 통과** (tool 34개)
- 문서 검사 109개 OK

### Day 4 설계 5번: 입력 검증 방식 (2026-12-13)

- Tool 7개의 인자가 모두 평면이라 custom validator를 유지
- `tools/definitions.py`의 JSON Schema 부분집합 + `tools/registry.py`의 `validate_arguments()`
- 에러는 `INVALID_ARGUMENTS` + 한국어 메시지 + `{field, reason}`
- 대안 `jsonschema`/Pydantic은 표준성·스키마 생성 장점이 있지만, 에러 매핑과 의존성이 추가됨
- 트리거: 중첩 객체·배열·`format` 필요, tool 수 증가, 스키마 drift
- [ADR-0018](adr/0018-custom-tool-validation.md)
- 테스트 **177개 통과**, 문서 검사 124개 OK

### Day 4 설계 6번: MCP adapter (2026-12-13)

- core `registry.run()`의 `{ok, tool, result|error}`는 유지
- `tools/mcp.py`가 JSON-RPC `initialize`, `tools/list`, `tools/call` 처리
- `POST /mcp`: parse error 400(`-32700`), notification 204, unknown method `-32601`, unknown tool/params `-32602`
- `tools/call` 결과: `content`(JSON text) + `structuredContent`(core 그대로) + `isError`
- `tests/test_mcp.py` 10개 + `tests/test_mcp_api.py` 5개 = 15개
- 전체 **192개 통과**, 문서 검사 **130개 OK**
- 제품 데모는 Agent→registry, MCP 데모는 `/mcp` 테스트 클라이언트/curl
- 외부 실제 클라이언트 연결은 선택. transport를 stdio/Streamable HTTP로 바꿔도 core는 그대로
- [ADR-0019](adr/0019-mcp-adapter.md)

### Day 4 설계 7번: 에러 코드와 HTTP 상태 (2026-12-14)

- 에러 코드 5개는 유지
- `TOOL_FAILED` HTTP 502 → **500** (예상 못한 실행 오류)
- `LLM_BAD_OUTPUT`은 **502** 유지 (LLM 응답 형식 오류)
- `INVALID_ARGUMENTS` 400, `UNKNOWN_TOOL`·`POST_NOT_FOUND` 404
- `LLM_FAILED` 분리는 Day 5 재시도 정책이 필요해질 때 백로그
- 테스트 2개 추가, 전체 **194개 통과**, 문서 검사 **130개 OK**

### Day 4 설계 8번: 호출 로그 (2026-12-14)

- 메모리 `deque(100)` + stdout 유지, `logs/tool_calls.jsonl` 추가
- `trace_id`/`step`으로 Agent 실행 단위 묶기, `GET /api/tools/logs?trace_id=...`
- arguments redaction: `post_id`·`scope`·`days`·`limit`·`tag`만 값, `title`·`body`·`query`는 `_len`·`_hash`
- 결과는 `result_keys`·`result_count`만
- rotation: `LOG_MAX_BYTES` 5MB × `LOG_BACKUP_COUNT` 3
- 테스트 7개 추가(redaction·trace 필터·JSONL·rotation·로그 실패 비치명), 전체 **201개 통과**, 문서 **135개 OK**
- [ADR-0020](adr/0020-tool-call-log.md)

### Day 4 설계 9번: `search_posts` 두 모드 (2026-12-14)

- `query` optional. 있으면 Dense 의미 검색, 없으면 `tag`·`days`·`keyword` 중 최소 하나로 최신순 조회
- browse는 `repo.list_posts_filtered()` 사용, `score=null`, `source_type=post`
- 결과에 `created_at`·`tags` 추가, 응답에 `mode=search|browse`
- query 없이 필터도 없으면 `INVALID_ARGUMENTS`
- 테스트 7개 추가(search/browse/필수 필터/API 스키마/repo 필터 3), 전체 **208개 통과**, 문서 **136개 OK**
- [ADR-0021](adr/0021-search-posts-modes.md)

### Day 4 설계 10번: `get_post` + Agent context limit (2026-12-14)

- `get_post`는 full 본문+댓글 유지, LLM-facing `include_comments`/`max_body_chars` 없음
- `agent/context.py`가 `limit_tool_result()`로 LLM messages에 넣기 전에 자름
- `get_post`는 body를 문장 경계에서, comments는 예산 안에서 유지
- `truncated`, `original_chars`, `body_truncated`, `comments_truncated` 메타
- 기본 `AGENT_TOOL_MAX_CHARS=8000`, 전체 messages 예산은 Day 5로 보류
- 테스트 6개 추가, 전체 **214개 통과**, 문서 **141개 OK**
- [ADR-0022](adr/0022-agent-context-limit.md)

### Duplicate threshold eval (2026-12-14)

- `eval/duplicate_pairs.json`: duplicate 15, similar 15, none 15 (수동 라벨)
- `scripts/eval_duplicate.py`: score 분포 + threshold 0.70~0.95 sweep
- duplicate: min 0.7694, median 0.8307, max 0.9159
- similar: min 0.6144, median 0.7234, max 0.8153
- none: min 0.4137, median 0.4445, max 0.5134
- `expected_post` hit@3: duplicate 15/15, similar 13/15
- 0.78: precision 0.933, recall 0.933, F1 0.933, similar FP 1, none FP 0
- 0.80: precision 0.923, recall 0.800, F1 0.857, similar FP 1, none FP 0
- 0.75: precision 0.882, recall 1.000, F1 0.938, similar FP 2
- 0.82: precision 1.000, recall 0.600, F1 0.750, similar FP 0
- 단일 threshold로 duplicate/similar를 완전히 분리하지 못한다. **3단계 0.80/0.70** 채택 ([ADR-0023](adr/0023-duplicate-levels.md)).
- 테스트 **217개 통과**, 문서 **149개 OK**

### Day 4 설계 11번: `detect_duplicate` 3단계 (2026-12-14)

- `duplicate` >= 0.80, `similar` 0.70~0.80, `none` < 0.70
- `is_duplicate`는 backward compatibility로 유지 (`level == duplicate`)
- `candidates`는 level과 무관하게 항상 반환. UI/Agent는 duplicate/similar일 때 보여줌
- 제목 정규화는 주 신호로 쓰지 않음
- 테스트 2개 추가, 전체 **219개 통과**, 문서 **150개 OK**
- [ADR-0023](adr/0023-duplicate-levels.md)

### Day 4 설계 12번: `suggest_tags` fallback (2026-12-14)

- LLM 우선, JSON 실패·빈 결과·LLM 예외면 기존 작성자 태그 빈도 fallback
- fallback은 제목·본문에 등장하는 기존 태그만 사용, 영문은 단어 경계
- `source: llm|fallback` 반환
- `autotag.generate()`가 `suggest_tags`를 호출하므로 글 저장 경로도 같은 fallback 재사용
- 테스트 4개 추가(LLM 성공/실패/예외/fallback 없음) + autotag 재사용 1개
- 전체 **223개 통과**, 문서 **153개 OK**
- [ADR-0024](adr/0024-suggest-tags-fallback.md)

### Day 4 설계 13번: 태그 정규화 alias (2026-12-14)

- 현재 `normalize_tags` 유지: trim·#·공백·소문자·중복·최대 5
- 한영 alias map은 보류. 사전만으로는 coverage·동음이의어·구·신조어를 해결하기 어렵다
- 작성자 태그 표시를 canonical로 바꾸지 않는다
- 검색 miss가 반복되면 AI-only alias 또는 임베딩 기반 canonical 정렬 검토
- 테스트 변경 없음, 전체 **223개 통과**, 문서 **153개 OK**
- [ADR-0025](adr/0025-tag-normalization-alias.md)

### Day 4 설계 14번: HTTP 노출 (2026-12-14)

- `/api/tools*`, `/mcp`, `/api/agent/run`은 localhost 전제, 인증 없음
- Flask 기본 바인딩 127.0.0.1, `debug=True`는 로컬 개발 전용
- 외부 MCP/원격 배포 시 reverse proxy 인증·HTTPS·optional token·`debug=False` 필요
- optional bearer token과 OAuth는 이번 범위에서 보류
- 테스트 변경 없음, 전체 **223개 통과**, 문서 **153개 OK**
- [ADR-0026](adr/0026-http-localhost-only.md)

### Day 4 설계 15번: 검증 엄격도 (2026-12-14)

- strict 유지: 미지 인자는 계속 `INVALID_ARGUMENTS`
- 미지 인자 오류 `details`에 `allowed` 키 목록 추가
- `top_k → limit` alias, `"5" → 5` coerce는 넣지 않음
- Agent는 allowed를 보고 다음 호출에서 인자를 고침
- 테스트 1개 수정, 전체 **223개 통과**, 문서 **153개 OK**
- [ADR-0027](adr/0027-strict-validation-allowed.md)

### Day 4 설계 16번: 테스트 전략 (2026-12-14)

- 기본 pytest는 unit/API mock 유지
- tool schema contract 30개 추가(parametrize 7개 tool):
  - metadata·inputSchema·handler
  - required ⊆ properties
  - 지원 타입·min/max
  - default 자기 schema 통과
  - list_tools/TOOLS/MCP 일치
- 실제 LLM은 eval 스크립트로 분리, pytest에는 넣지 않음
- 전체 **253개 통과**, 문서 **153개 OK**
- [ADR-0028](adr/0028-test-strategy-schema-contract.md)

### Day 4 설계 17번: ADR 타이밍 (2026-12-14)

- Day 5는 설계 메모 → 사용자 확인 → TDD 구현 → 결정 시점 ADR 순서
- 검토용 메모: `docs/plans/day5-agent-design.md`
- Day 4 리뷰 17개 완료
- 테스트 변경 없음, 전체 **253개 통과**, 문서 **153개 OK**
- [ADR-0029](adr/0029-day5-design-first.md)

### Day 5 설계 1번: 요청 유형 (2026-12-14)

- 별도 classifier/router 없이 LLM-only tool 선택
- UI/API는 선택적 `intent`를 hint로 전달
- 자유 채팅은 `auto`, 요청 유형은 tool 결과로 사후 기록
- classifier/router는 모델 라우팅 표/eval 이후 `RouteDecision` seam에 추가
- [ADR-0030](adr/0030-day5-request-intent.md)
- 테스트 변경 없음, 전체 **253개 통과**, 문서 **153개 OK**

### Day 5 설계 2번: tool 선택/모델 seam (2026-12-14)

- native function calling, tool 7개 전체, tool prefilter 없음
- `tool_hint`는 soft constraint
- `RouteDecision {route, workflow, initial_model, step_policy, tool_hint, reason}`
- `model="default"` = 설정된 chat model, `model=None` = LLM 없이 deterministic 실행
- 현재 `DefaultRouter`/`StepPolicy`는 default/None만 반환
- multi-model router/step policy는 나중에 같은 seam에 추가
- [ADR-0031](adr/0031-day5-default-model-seam.md)
- 테스트 변경 없음, 전체 **253개 통과**, 문서 **153개 OK**

### Day 5 설계 3번: 루프 종료 (2026-12-14)

- step = LLM 호출 1회, 전역 `MAX_STEPS=8` + `RouteDecision.max_steps`
  - 기본 5, writing_check 3, post_summary 2, simple_qa 4, complex_qa 8
- step당 최대 tool call 3개
- context는 step 간 공유
- 마지막 turn은 `tools` 제거 또는 `tool_choice=none`으로 finalize
- 마지막에 tool 요청/빈 응답이면 `partial`/`insufficient`, `stop_reason=max_steps`, `can_continue=true`
- 같은 `(tool, normalized_args)` 반복은 실행하지 않고 finalize
- [ADR-0032](adr/0032-day5-loop-end.md)
- 테스트 변경 없음, 전체 **253개 통과**, 문서 **153개 OK**

### Day 5 설계 4번: 반복 호출 감지 (2026-12-14)

- run-level `CallLedger`, key=`(tool, canonical_json(args))`
- object key 정렬, 문자열 trim/공백 축약, 배열 순서 유지
- 성공 후 같은 호출 → skip + finalize
- 오류 후 1회 재시도, 2회째 오류 → finalize
- `result_hash`는 보조 로그(`possible_exhaustion`)로만
- escalation 시 ledger 유지(continue) 또는 요약(clean replan)
- [ADR-0033](adr/0033-day5-call-ledger.md)
- 테스트 변경 없음, 전체 **253개 통과**, 문서 **153개 OK**

### Day 5 설계 5번: 로그와 context (2026-12-14)

- run 로그: `logs/agent_runs.jsonl` 1 run 1줄 + 메모리 최근 100개
- `trace_id`로 tool 로그(`logs/tool_calls.jsonl`)와 연결
- 요청/답변 원문 대신 길이/해시/출처 ID
- per-tool `AGENT_TOOL_MAX_CHARS=8000`
- global `AGENT_CONTEXT_MAX_CHARS=24000`, 초과 시 오래된 tool 결과 제거 + stub/truncated
- system/user/finalization 메시지는 유지
- [ADR-0034](adr/0034-day5-agent-log-context.md)
- 테스트 변경 없음, 전체 **253개 통과**, 문서 **153개 OK**

### Assistant 중복 요청 가드 (2026-12-14)

- Enter keydown이 `button.disabled`를 우회해 요청이 2개 갈 수 있던 문제
- `inFlight` guard + input/button disable + `e.isComposing` 확인
- 늦게 도착한 응답이 이전 응답을 덮어쓰는 현상 방지
- `test_assistant_page_guards_duplicate_requests` 추가
- 전체 **254개 통과**, 문서 **153개 OK**

### Day 5 설계 6번: 실패 시 최종 답변 (2026-12-14)

- status: `answer` | `partial` | `insufficient` | `error`
- direct sources + 일부 실패 → partial, finalize LLM 1회
- related만 있음 → partial, LLM 없이 고정 문구 + related
- sources/related 모두 없음 → insufficient, LLM 없이 고정 거절
- 인프라 실패 → error, 안전한 메시지 + `tools_failed`
- `tools_used`/`tools_failed`, `stop_reason`, `can_continue`
- “안녕” 사례는 related가 있으면 insufficient가 아니라 partial
- [ADR-0035](adr/0035-day5-failure-answer.md)
- 테스트 변경 없음, 전체 **254개 통과**, 문서 **153개 OK**

### Day 5 설계 7번: write 화면 AI 점검 (2026-12-14)

- write 화면은 `/api/agent/run` 1회 호출
- body: `intent=writing_check`, `draft`
- router가 writing_check workflow로 라우팅
- detect_duplicate(None) → suggest_title(small) → suggest_tags(small)
- 응답: duplicate/titles/tags/tools_used/tools_failed/trace_id
- 저장은 기존 `POST /api/posts`가 담당, AI 점검은 저장하지 않음
- 일부 실패는 partial로 나머지 결과 표시
- [ADR-0036](adr/0036-day5-write-check.md)
- 테스트 변경 없음, 전체 **254개 통과**, 문서 **153개 OK**

### Day 5 설계 8번: 응답 계약 (2026-12-14)

- 공통 envelope: trace_id, status, route, workflow, tools_used, tools_failed, stop_reason, can_continue, steps, elapsed_ms, error
- result: general(answer/sources/related/cases/max_score), writing_check(duplicate/titles/tags)
- HTTP: semantic status 200, 요청 오류 400, 인프라 오류 502/500
- 원문 예외/스택 미노출
- [ADR-0037](adr/0037-day5-agent-response.md)
- Day 5 설계 8/8 완료. 테스트 변경 없음, 전체 **254개 통과**, 문서 **153개 OK**

### Day 5 구현 1: Agent loop skeleton (2026-12-14)

- `agent/types.py`: RouteDecision, ToolCall, Selection
- `agent/router.py`: DefaultRouter (agent/default/max_steps)
- `agent/loop.py`: selector→executor→messages, finalize on max_steps
- fake selector/executor로 5개 테스트
  - tool 없는 final
  - tool 실행 후 final
  - max_steps finalize
  - tool 실패 partial
  - finalize에서 tool call 무시
- 전체 **259개 통과**, 문서 **153개 OK**

### Day 5 구현 2: native function calling (2026-12-14)

- `llm.chat_tools()`: tools/tool_choice 전달, assistant tool_calls 정규화
- `agent/selector.LlmToolSelector`: tool_calls → `Selection`, finalize는 tools 없이 호출
- `registry.openai_tools()`: `inputSchema` → OpenAI function schema
- 테스트 8개 추가(LLM adapter 3, selector 4, openai_tools 1)
- 실제 qwen3:8b 호출 확인: `search_posts({"tag":"RAG"})` tool_call 반환
- 전체 **267개 통과**, 문서 **156개 OK**

### Day 5 구현 3: RequestRouter + writing_check + API (2026-12-14)

- `agent.router.RequestRouter`: `intent=writing_check` + draft → workflow, 그 외 → agent
  - writing_check는 draft title/body 필수, `max_steps=3` (ADR-0032 route 표)
  - `auto`는 `question` 필수
- `agent.workflows.run_writing_check()`: `detect_duplicate` → `suggest_title` → `suggest_tags` 고정 실행
  - 전부 성공 `answer`, 일부 실패 `partial`, 전부 실패 `error`
  - workflow `steps=3`은 LLM 호출이 아니라 tool 단계 수
- `agent.loop.AgentLoop`: workflow route면 runner로 위임, 아니면 기존 loop
- `POST /api/agent/run`: 501 제거, 공통 envelope 반환. 입력 오류 400, agent 인프라 오류 502
- 테스트 16개 추가 (router 6, workflow 5, API 5)
- 전체 **283개 통과**, 문서 **158개 OK**

### Day 5 구현 4: CallLedger + context budget + run log (2026-12-14)

- `agent.ledger.CallLedger`: key `(tool, canonical_json(args))`
  - object key 정렬, 문자열 공백 축약, `query`/`keyword`/`tag`만 casefold
  - 성공 반복 → 실행 없이 finalize, `stop_reason=repeated_call`, `can_continue=true`
  - 오류 1회 재시도 허용, 2회째 오류면 finalize
  - 같은 result hash가 다른 key에서 나오면 `possible_exhaustion` 로그 신호
- `agent.context.apply_budget()`: global 24000자, 매 LLM 호출 전 적용
  - 초과 시 오래된 tool 결과부터 `{tool, post_ids, summary}` stub으로 교체
  - `limit_tool_result()`의 tool별 8000자 제한과 함께 loop에서 적용
- `agent.runlog`: `logs/agent_runs.jsonl` 1 run 1줄 + 메모리 deque(100)
  - `GET /api/agent/runs?limit=20&trace_id=...`
  - step detail은 `args_summary` redaction만 저장. 요청/답변/본문 원문 없음
  - loop가 `trace_id`/`step`을 `registry.run()`에 넘겨 tool 로그와 연결
- step당 tool 3개 초과분은 `NOT_EXECUTED` tool 응답으로 남겨 assistant tool_calls와 메시지 순서를 보존
- global stub은 `get_post` 결과의 `post.id`도 `post_ids`에 포함
- 테스트 30개 추가 (ledger, context, runlog/rotation, loop 반복/예산/로그, API, 모델 해석)
- live `intent=auto`: "게시판에서 RAG 관련 글 찾아줘" → `search_posts(tag=RAG)`, 2 step, status answer
  - run 로그와 tool 로그가 같은 trace_id, step 1로 연결됨
- live `intent=auto`: "이번 주 RAG 관련 글 있어?" → `weekly_report(days=7)`, 2 step, 6.8초
  - run 로그 `context_chars=600`, tool 로그 step 1 일치
  - 기대는 `search_posts(days=7, tag=rag)`이므로 tool 선택 유도는 6단계에서 보강
- live `intent=writing_check`: 3 step, run 로그 `steps_detail` 3개, tool 로그 step 1~3 일치
- **버그 발견/수정**: `model="default"`가 실제 API에 그대로 전송돼 404
  - `llm.chat`/`llm.chat_tools`가 `default`를 `config.LLM_MODEL`로 해석하도록 수정
  - 회귀 테스트 2개 추가
- 전체 **313개 통과**, 문서 **170개 OK**

### Day 5 구현 5: write 화면 AI 점검 연결 (2026-12-14)

- `write.html` "AI로 점검" → `POST /api/agent/run` `{intent:"writing_check", draft}`
- 점검 중 `checkInFlight` guard + 버튼 비활성화, 저장 중 `saveInFlight` guard
- 결과 렌더
  - duplicate level/max_score/candidates → 글 링크
  - titles 버튼 → `#title` 반영
  - tags 버튼 → `#tags` append, 중복 제거
  - tools_failed/status/trace 표시
- 저장은 기존 `POST /api/posts`가 담당. AI 점검은 저장하지 않음
- 프론트 테스트 2개 추가, 정적 페이지 common.js 검사에 write.html 포함
- browser smoke: 실제 점검 → 중복 없음, 후보 3, 제목 2, 태그 3 표시
  - 제목 후보 클릭 → `#title` 반영
  - `#kubernetes` 태그 클릭 → `#tags`에 반영
- 전체 **315개 통과**, 문서 **170개 OK**

### Day 5 구현 6: 일반 Agent 근거 + post_summary + 통합 검증 (2026-12-14)

- 일반 Agent 근거: `agent.evidence.Evidence`가 `search_posts`/`get_post`/`summarize_thread` 결과를 `sources`/`related`/`max_score`로 정리
  - tool 결과가 없으면 LLM 답변을 버리고 `insufficient` 고정 문구
  - `weekly_report`는 sources 없이 report evidence로 `answer`
- tool 선택 유도: system prompt에 "게시판 주제 질문은 반드시 search_posts 먼저"와 예시 추가
  - `weekly_report` 설명에서 "특정 주제 글 목록 검색에는 쓰지 않는다" 명시
- 제목 없는 글 요약: `intent=post_summary`
  - `search_posts(query, limit=5)` → 후보 점수 차이 `< RAG_MARGIN`이면 `needs_choice`
  - 후보 선택 후 `post_id`로 `summarize_thread(scope)` 실행
- AI 도우미: "글 요약" 버튼 + 후보 버튼. 후보 클릭 시 `post_id`를 붙여 재요청
- 통합 테스트 3개 (실제 registry + 임시 DB, LLM만 fake)
  - listing → search_posts → sources
  - post_summary → needs_choice → 선택 요약
  - writing_check → duplicate/title/tags
- Agent eval 5/5 통과, 79.9초
  - 이번 주 RAG: `search_posts(query="RAG", days=7)`, 5 sources, answer, 43.3초
  - 문맥 교환 비용: `search_posts(query="문맥 교환 비용")`, 5 sources, answer, 18.6초
  - 이번 주 뭐가 올라왔어: `weekly_report(days=7)`, sources 0, answer, 15.1초
  - 고양이 사료: tool 없이 `insufficient`, 2.9초
  - RAG 글 요약: `needs_choice=True`, `search_posts`, 0.1초
- **발견/수정**: "문맥 교환 비용" 질문이 tool 없이 답해 `insufficient`
  - system prompt에 검색 예시를 추가한 뒤 `search_posts` → sources 5개, answer로 통과
- 테스트 28개 추가, 전체 **343개 통과**, 문서 **174개 OK**

### Day 5 보정: 자유 질문을 Agent auto로 전환 (2026-12-14)

- 재현: `다시 돌아와서 이틀 전에 올라온 문맥 교환 관련 글 보여줘`
  - RAG `/api/rag/ask`: `mode=insufficient`, related 3개, max_score 0.6177
  - 원인: RAG는 `이틀 전` 날짜 조건을 검색에 넣지 않고, created_at도 프롬프트에 없다. 목록 요청을 일반 답변으로 채점한다.
- 같은 질문을 Agent `auto`로 실행
  - `search_posts(query="문맥 교환", days=2)` → 2개
  - `get_post(...)` → 2026-12-12 글 요약
  - `status=answer`, sources 2개
- `assistant.html`의 "질문" 버튼을 `/api/agent/run` `intent=auto`로 변경
  - "글 요약"은 `post_summary`, 글쓰기 "AI로 점검"은 `writing_check`
  - `/api/rag/ask`는 UI에서 호출하지 않고 RAG 단독 호출·eval용으로 유지
- 프론트 테스트 1개 추가, 전체 **344개 통과**, 문서 **174개 OK**

### Day 5 보정: snippet을 요약으로 오인하던 문제 (2026-12-14)

- 원인: `search_posts`는 160자 `snippet`만 반환하는데, final LLM이 이를 "요약"이라고 부를 수 있었다.
- 수정
  - system prompt: snippet은 미리보기, 목록은 제목/작성일/태그/링크/미리보기, 요약은 `summarize_thread` 결과만 사용
  - `search_posts` `mode=search`: top1 대비 `AGENT_SEARCH_MARGIN`(기본 0.15) 미만 결과를 tool 단계에서 제외
  - 예: 문맥 교환 0.6553 vs RAG 가이드 0.4572 → RAG 가이드 제거
- live `이틀 전에 올라온 문맥 교환 관련 글 요약해줘`
  - `search_posts(query="문맥 교환", days=2)` → 1개
  - `summarize_thread(post_id, scope="all")` → 실제 본문/댓글 요약
  - `status=answer`, sources 1개
- live `이틀 전에 올라온 문맥 교환 관련 글 보여줘`
  - `search_posts(...)` → 1개
  - 답변은 제목/작성일/태그/**미리보기**/링크, "요약"이라는 표현 없음
- 테스트 **345개 통과**, 문서 **174개 OK**

### 정리: retriever dead code 제거 (2026-12-14)

- `rag/retriever.group_posts()`의 `return` 뒤에 있던 도달 불가능한 중복 코드 제거
- `group_posts`가 글당 최고 점수 청크를 유지하는지 테스트 1개 추가
- 동작 변경 없음. 전체 **346개 통과**, 문서 **174개 OK**

### 청킹 전략 실험: 긴 글 확장 + fixed/semantic/hierarchical 비교 (2026-12-15)

- 긴 다주제 글 3개 추가
  - DB 인덱스/트랜잭션 격리, 네트워크 TLS/HTTP/2/타임아웃, 컨테이너/쿠버네티스 운영
  - seed 54 → **57개**, 댓글 69 → **75개**, 현재 문장 청킹 기준 청크 164 → **195개**
  - `board.db`에도 3개 추가 적재, `rag.index --missing`으로 31청크 인덱싱
- 긴 글 구간 질문 20개 추가 (`eval/chunking_questions.json`)
  - 각 질문의 정답 문구가 top chunk/top 3 chunk/확장 context 안에 있는지 평가
  - 문장 경계 비교를 위해 정답 문구는 한 문장 안에 있도록 정규화
- 같은 seed, `bge-m3`, 검색·패키징을 고정하고 청커만 바꿔 비교

| 전략 | 청크 수 | 평균/최대 | 문장 끝 | 인덱싱 ms | 기존 hit@3 | 긴 글 chunk@1 | 긴 글 chunk@3 | 긴 글 context@3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| fixed 500/100 | 198 | 298/500 | 68% | 9,405 | 28/28 | 15/20 | 19/20 | 19/20 |
| sentence 500/700/1 (현재) | 195 | 282/500 | 100% | 8,894 | 28/28 | 14/20 | **20/20** | **20/20** |
| semantic 0.50 | 164 | 328/700 | 100% | 24,190 | 28/28 | 15/20 | 18/20 | 18/20 |
| semantic 0.60 | 213 | 265/700 | 100% | 25,018 | 28/28 | 12/20 | 17/20 | 17/20 |
| hierarchical parent1500/child300 | 289 | 205/300 | 100% | 10,782 | 28/28 | **18/20** | **20/20** | **20/20** |

- 기존 검색 42문항 post-level hit@3는 모든 전략 28/28, unrelated false answer는 0/12로 동일했다.
- fixed는 문장 중간 절단이 32% 발생했고, 문장이 청크 경계에 걸린 긴 글 #20을 top-3에서 놓쳤다.
- semantic은 문장 임베딩 때문에 인덱싱이 약 2.7배 느렸고, 이 코퍼스/구현에서는 긴 글 chunk@3가 18/20, 17/20으로 더 낮았다.
- hierarchical은 긴 글 chunk@1이 18/20으로 가장 좋았지만 chunk@3/context@3는 현재와 같은 20/20이었고, 청크 수 +48%, 인덱싱 +21%, parent 저장·확장 로직이 추가로 필요하다.
- 현재 문장 청킹은 긴 글 chunk@3/context@3 20/20, 문장 끝 비율 100%, 가장 빠른 인덱싱(8.9s)을 보였다.
- 결론: 현재 문장 경계 청킹 유지 ([ADR-0038](adr/0038-chunking-strategy-experiment.md)). 실험 모듈 `rag/chunkers.py`와 `scripts/eval_chunking.py`는 재현용으로 남긴다.
- 테스트 6개 추가, 전체 **352개 통과**, 문서 **185개 OK**

### compose_draft tool + write 화면 AI 초안 채우기 (2026-12-16)

- `compose_draft` tool 추가 (Tool 7 → 8개)
  - 입력: `topic` 필수, `title`/`body` 선택 힌트
  - 처리: `search_posts(query=topic, limit=3)` → top 글 `get_post` → LLM 제목/본문 JSON → `suggest_tags`
  - 출력: `{title, body, tags}`만 반환. 저장·발행하지 않는다
  - 관련 글이 없으면 주제/힌트만으로 초안을 만들고 참고 글이 없음을 프롬프트에 명시
- write 화면 "AI 초안 채우기" 버튼
  - `topic = 현재 제목 || 현재 본문`, title/body를 힌트로 `POST /api/tools/compose_draft` 직접 호출
  - 응답의 title/body/tags를 입력칸에 채움. 저장은 기존 `POST /api/posts`
  - `draftInFlight` guard로 중복 요청 차단
- Agent auto에서 compose_draft를 호출해도 성공한 작업 결과로 `answer` 상태 유지 (검색 근거는 없음)
- 테스트 11개 추가 (test_tools 4, API 1, evidence 1, schema contract 4, 프론트 1)
- live `compose_draft(topic="쿠버네티스 probe")`
  - 45.8초, `title="쿠버네티스에서의 probe 기능과 운영 팁"`, tags 5개, body 1,154자
  - DB 글 수 57 → 57 (저장 없음)
- 전체 **363개 통과**, 문서 **187개 OK**

### AI 도우미 답변에 tool 목록 표시 (2026-12-16)

- `assistant.html`에 `#tools` 영역 추가
  - `renderAgentResult()`에서 `tools_used`(중복 제거)와 `tools_failed`(tool/코드)를 답변 아래 meta line으로 표시
  - tool이 없으면 `사용한 tool 없음` 표시
  - 새 요청 시작 시 `begin()`에서 이전 tool 표시 초기화
- 기존 Agent run/자유 질문·글 요약 응답에 추가 API 변경 없이 envelope의 `tools_used`/`tools_failed`를 그대로 사용
- 정적 프론트 테스트 1개 추가, JS 문법 검사 통과
- 전체 **364개 통과**, 문서 **187개 OK**

### 후보에 comment_count 포함 (2026-12-16)

- `retriever.search`가 글의 댓글 수(`len(post["comments"])`)를 결과에 포함
- `search_posts` query/browse 결과와 `_candidate`(`search_posts`·`detect_duplicate` 후보)에 `comment_count` 추가
- `post_summary`의 `needs_choice` 후보와 `agent.evidence` sources에 `comment_count` 전달
- AI 도우미 후보/근거 목록과 글쓰기 중복 후보 UI에 `댓글 N` 표시
- live `search_posts(tag="rag")`: 후보 3개의 댓글 수 2, 2, 1 확인
- 테스트 1개 추가 + 기존 후보/근거/프론트 테스트 보강, JS 문법 검사 통과
- 전체 **365개 통과**, 문서 **187개 OK**

### LLM_FAILED 분리 (2026-12-16)

- `llm.LLMError` + `llm._call`: `embed`/`chat`/`chat_tools`의 `openai.OpenAIError`를 `LLMError`로 감싸 provider 원문 예외를 노출하지 않음
- `registry.run`: `LLMError` → `{ok:false, error:{code:"LLM_FAILED", message:"LLM 호출에 실패했습니다."}}`, call log `error=LLM_FAILED`
  - 그 외 예상 못한 예외는 기존 `TOOL_FAILED`(500) 유지
  - `suggest_tags`의 LLM 실패 fallback은 기존대로 성공 처리
- HTTP:
  - `POST /api/tools/<name>`: `LLM_FAILED` → 502
  - `POST /api/agent/run`: AgentLoop 오류 run 기록 후 `LLMError` → `{status:"error", error:{code:"LLM_FAILED"}}` 502
- 테스트 7개 추가 (LLM wrapper 3, registry 2, tool API 1, agent API 1)
- 전체 **372개 통과**, 문서 **188개 OK**

### 태그 alias map + alias 인식 필터 (2026-12-16)

- `tags.py`에 사람이 관리하는 `TAG_ALIASES` 추가
  - 한영 대응 예: `임베딩`→`embedding`, `운영체제`→`os`, `문맥 교환`→`context-switching`
  - 표기 변형 예: `embeddings`→`embedding`, `db`→`database`, `context switching`→`context-switching`
  - `normalize_tags()`가 기본 정규화 후 alias 적용, 그 다음 중복 제거·최대 5개
- 후보 문서 `docs/tag-alias-candidates.md` 추가
  - accepted/pending/rejected와 근거 기록, 런타임에는 읽지 않음
  - pending 예: `teamwork`/`collaboration`, `scheduler`/`scheduling`, `code_review`/`codequality`/`quality_assurance`
  - rejected 예: `process`/`thread`, `cache`/`redis`
- alias 인식 검색 필터
  - `tag_variants()`가 canonical+alias 그룹을 만들고 `list_posts_filtered`·`count_posts`·`all_chunks`가 `IN (...)`으로 매칭
  - 기존 글 태그는 마이그레이션하지 않음. `tag_counts()`는 alias를 canonical로 합산
- live 확인 (현재 DB 57글)
  - `tag=임베딩` / `tag=embedding` → 8개 글
  - `tag=운영체제` → 13개 글, `tag=문맥 교환` → 6개 글
  - `tag=db` / `tag=database` → 2개 글
  - canonical 태그 종류 76 → 74 (`embeddings`/`embedding`, `db`/`database` 합산)
- 테스트 5개 추가 + 기존 태그 기대값 갱신, 전체 **377개 통과**, 문서 **189개 OK**

### eval 확장: 검색 60 · duplicate 60 · 태그 10 · Agent 실패 분류 (2026-12-16)

- **검색 eval 42 → 60문항**
  - tune 23 → 30 (긴 글 신규 7 answerable)
  - held-out 19 → 30 (긴 글 신규 8 answerable + unrelated 3)
  - live 결과: tune answerable 18 (hit@1 15, hit@3 18), held-out answerable 25 (hit@1 24, hit@3 25)
  - 전체 answerable hit@3 43/43, unrelated max tune 0.546 / held-out 0.486
  - threshold 0.55: tune/held-out 모두 false refusal 0, false answer 0
- **duplicate eval 45 → 60쌍** (duplicate 20, similar 20, none 20; 긴 글 5쌍 + 기존 주제 10쌍 추가)
  - 점수 분포: duplicate min 0.6925 / median 0.8146 / max 0.9159, similar 0.5674 / 0.7188 / 0.8153, none 0.3864 / 0.4407 / 0.5134
  - expected_post hit@3: duplicate 20/20, similar 18/20
  - threshold 0.75: precision 0.895, recall 0.850, F1 0.872
  - threshold 0.78: 0.933 / 0.700 / 0.800
  - threshold 0.80: 0.923 / 0.600 / 0.727
  - threshold 0.82: 1.000 / 0.450 / 0.621
  - **발견**: 새 긴 다주제 글의 한 구간을 패러프레이즈한 duplicate 쌍이 0.69~0.77로 낮게 나왔다. 후보 top에는 모두 올랐지만 전체 글 유사도가 희석됨. 후속 재검토에서 0.75/0.70으로 조정 (아래 섹션).
- **태그 품질 eval 10문항** (`eval/tag_questions.json`, `scripts/eval_tag.py`)
  - `suggest_tags` 실제 LLM 결과를 expected/acceptable/must_not으로 채점
  - full coverage 5/10, avg coverage 0.775, avg precision 0.520, must_not 0, source llm 10 / fallback 0
  - LLM이 `스레드풀`, `최적부분구조`, `networkdebugging`, `http2`, `hitk` 같은 비canonical 태그를 만들어 precision이 낮아짐
- **Agent eval 실패 유형 분류**
  - `classify_failures`: `tool_selection` / `status_mismatch` / `missing_sources` / `missing_evidence` / `exception`
  - live Agent eval 5/5 통과, 66.8초 (실패 유형 없음)
- 테스트 8개 추가 (eval 데이터 정합성 4, 태그 지표 2, Agent 실패 분류 2), 전체 **385개 통과**, 문서 **193개 OK**

### duplicate threshold 재검토: 0.80 → 0.75 (2026-12-16)

- 60쌍 점수·threshold별 오류 분석
  - short(<1,500자) duplicate 15/15가 0.80에서 12/15, 0.75에서 15/15
  - long(>1,500자) duplicate 5쌍은 0.80에서 0/5, 0.75에서 2/5 (0.7607, 0.7723)
  - similar FP: 0.80 1건 → 0.75 2건 (추가 0.7652; 기존 FP 0.8153)
  - none FP: 모든 후보 threshold에서 0건 (none 최고 0.5134)
- 후보 threshold 비교
  - 0.75: precision 0.895, recall 0.850, F1 0.872
  - 0.78: 0.933 / 0.700 / 0.800
  - 0.80: 0.923 / 0.600 / 0.727
  - 0.82: 1.000 / 0.450 / 0.621
- 글 길이별 동적 threshold(short 0.78 / long 0.74 등)는 최고 F1 0.842로 전역 0.75보다 낮고 복잡해 제외
- 결정: `DUPLICATE_THRESHOLD` 기본값 0.80 → **0.75**, `SIMILAR_THRESHOLD` 0.70 유지 ([ADR-0042](adr/0042-duplicate-threshold-075.md)). ADR-0023은 부분 대체.
- 테스트 1개 추가(경계 0.75), 전체 **386개 통과**, 문서 **193개 OK**

### AI 태그 파생 데이터 (2026-12-12)

- `posts.tags`는 작성자 표시용으로 그대로 유지
- `post_ai_tags(post_id, tag, model, created_at)`에 AI 태그 저장
- 글 저장 후 `AUTO_TAG=1`이면 `suggest_tags` tool로 생성·저장
- AI 태그 실패는 글 저장을 막지 않음
- `search_posts(tag=..., include_ai_tags=true)`로만 검색에 사용
- 기존 글 재생성: `scripts/backfill_ai_tags.py`
- 테스트 6개: 저장/실패 허용/표시 분리/필터/boolean 검증/API 생성

### Day 4 보강: 키워드 검색 + AI 요약 버튼 (2026-12-12)

- 과제의 `search_posts` "키워드, 태그, 기간" 요구에 맞춰 `keyword` 인자 추가
  - 검색 전에 title/body 부분 문자열로 후보를 제한한 뒤 Dense 순위
  - `keyword="문맥"` → "문맥 교환 정리"만 반환
- 게시글 상세의 AI 요약 버튼을 `summarize_thread(post_id, scope="all")`에 연결
  - placeholder "Day 3에 연결됩니다" 제거
- 테스트 **157개 통과** (tool 34개)
- 문서 검사 109개 OK

### 제목 명시 글 요약 (2026-12-12)

- "프로젝트 회고: 협업 방식 개선 전략 이라는 게시글 댓글 내용 정리해줘"
- 검색 1위는 타깃 글(0.6954)이었지만, 2콜 grading이 타깃을 direct에서 제외
- 다른 글("리뷰 미팅...")의 댓글만 direct로 남아 그 댓글로 답변, `sources`도 다른 글
- 수정: 제목 + 요약 의도면 `rag/summary.py`가 요청 범위를 요약
  - `댓글`/`코멘트` → comments
  - `본문`/`글 내용` → post
  - 둘 다 또는 범위 없음 → all
- 결과: `sources`가 타깃 글로 고정되고, 다른 글의 댓글은 프롬프트에 들어가지 않음
- 댓글 범위에서 댓글이 없으면 LLM 호출 없이 "이 글에는 댓글이 없습니다."
- `scope` 프롬프트를 명시하고, 모델이 `[글 요약]`을 섞어도 `_strip_scope_sections`로 범위 밖 섹션 제거
- 테스트 8개 추가(본문·전체·tool scope·섹션 제거 3), [ADR-0014](adr/0014-named-post-summary.md)

### seed 보강 + held-out eval (2026-12-13)

- seed 34 → **52개** (targeted 18: DP 정의, TLB/캐시, 긴 글, 거의 중복 2쌍, 태그 없는 글 2개, 논쟁 댓글, 날짜 분산)
- 댓글 65개, 청크 **142개** (재인덱싱)
- AI 태그 backfill 52개 완료
- eval 23 → **40문항**: tune 23 + held-out 17
- tune: answerable 11 hit@1 **8**, hit@3 11, 최저 0.624
- held-out: answerable 15 hit@1 **15**, hit@3 15, 최저 0.624
- unrelated 최고: tune 0.546, held-out 0.472
- threshold 0.55: tune/held-out 모두 false refusal 0, false answer 0
- tune hit@1 하락은 hard negative 증가 때문이며 hit@3는 유지
- 테스트 **177개 통과**, 문서 검사 124개 OK

### 답변 eval (2026-12-13)

- `eval/answer_questions.json` 13문항: 답변 가능 11, 관련 0, 무관 2
  - (RAG 평가 질문은 실제로 답변 가능해 `answerable`로 수정)
- `scripts/eval_answer.py`: source/refusal/must_not/키포인트/context recall 결정적 검사
- 기존 11문항 MMR 2회: source fail 0, refusal fail 0, must_not fail 0
- 기존 11문항 키포인트 누락 1건 (실행마다 다른 질문: 1회 문맥 교환, 2회 DP)
- 다중 청크 질문(11번)은 2회 모두 3/3
- 긴 글 2문항 추가 후 13문항 최종 1회: source/refusal/must_not fail 0
  - 문맥 교환+스케줄링: 키포인트 2/4, context 3/4
  - RAG 청킹+평가: 키포인트 0/4, context 2/4
- 실행마다 키포인트 누락 2~3건 (8B 비결정성)
- 평균 청크 2.0, 평균 프롬프트 718자, 평균 응답 시간 7.8초
- 8B 비결정성 때문에 1회 통과가 보장은 아니며, 누락은 `리뷰`로 표시하고 사람이 최종 확인

### 청크 패키징 A/B (2026-12-13)

- `single` / `adaptive` / `mmr`을 11문항으로 비교
- deterministic fail: 모두 0
- 키포인트 누락(1회): single 2, adaptive 1, mmr 1 (2회 모두)
- 평균 청크: single 1.3, adaptive 1.5, mmr 1.8
- 평균 프롬프트: single 585자, adaptive 636자, mmr 591자
- 평균 응답 시간(1회): single 16.1초, adaptive 37.1초, mmr 8.1~8.5초
- 5청크 글의 "정의·비용·측정" 질문: single/adaptive 2/3, **mmr 3/3 (2회 모두)**
- 결론: 기본 MMR, single/adaptive는 비교·롤백용 ([ADR-0017](adr/0017-mmr-default.md))

### 긴 글 seed + MMR 3 vs 5 (2026-12-13)

- seed 52 → **54개**, 댓글 65 → **69개**, 청크 142 → **164개**
- 긴 글 2개 추가: "문맥 교환과 스케줄링을 깊이 파고들기" 3,709자/11청크, "RAG 검색·청킹·평가 실전 가이드" 3,828자/11청크
- AI 태그 backfill 54개 완료
- 검색 eval 40 → **42문항**: tune 23 + held-out 19
  - tune answerable 11: hit@1 8, hit@3 11
  - held-out answerable 17: hit@1 **16**, hit@3 **17**
  - held-out unrelated 2 최고 0.486
  - threshold 0.55: tune/held-out 모두 false refusal 0, false answer 0
- 답변 eval 11 → **13문항**: 긴 글 2문항 추가

MMR 선택 청크 수 비교 (같은 13문항):

| 항목 | MMR 3청크 (기본) | MMR 5청크 |
|---|---|---|
| source/refusal/must_not fail | 0 | 0 |
| context recall (문맥 교환 / RAG) | 3/4, 2/4 | **4/4, 3/4** |
| 답변 키포인트 (문맥 교환 / RAG) | **2/4, 0~1/4** | 1/4, 0/4 |
| 평균 청크 | 2.0 | 2.9 |
| 평균 프롬프트 | 718자 | 980자 |
| 평균 응답 시간 | 7.8초 | 9.8초 |

- 5청크는 context recall을 올렸지만 답변 커버리지는 악화됐다. 8B가 긴 context에서 핵심을 놓치는 생성 병목이다.
- 그래서 `RAG_MMR_CHUNKS=3`을 유지한다. 긴 글 누락은 검색/MMR이 아니라 프롬프트·모델 문제로 분리해 기록한다.
- 이 비교는 로컬 qwen3:8b 기준이다. 운영 Gemini로 전환하면 13문항으로 3 vs 5를 재평가한다.
- 테스트 **177개 통과**, 문서 검사 124개 OK

## 재현 방법

```bash
.venv/bin/python seed/load.py --reset
.venv/bin/python -m rag.index --all
.venv/bin/python scripts/backfill_ai_tags.py
.venv/bin/pytest -q
.venv/bin/python scripts/check_docs.py
.venv/bin/python scripts/eval_answer.py
```
