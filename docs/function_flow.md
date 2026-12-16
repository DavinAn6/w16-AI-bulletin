# 함수 흐름

코드가 실제로 어떤 순서로 호출되는지 정리한다. **함수의 시그니처·호출 관계가 바뀌면 이 문서도 함께 갱신한다.**

## 0. 레이어

| 레이어 | 파일 | 역할 |
|---|---|---|
| HTTP | `app.py` | 라우팅, 입력 검증, 응답 코드 |
| Tool | `tools/*` | tool 정의·검증·실행·호출 로그 |
| 도메인 | `rag/*`, `tags.py` | 문서 변환, 청킹, 인덱싱, 태그 정규화 |
| 인프라 | `repo.py`, `llm.py` | SQL, LLM·임베딩 호출 |
| 스크립트 | `seed/*`, `rag/index.py` | 배치 생성·적재·재인덱싱 |

### 0.1 파일 역할

| 파일 | 역할 |
|---|---|
| `app.py` | Flask 라우트. 게시판·RAG·tool API, 오류 코드 |
| `autotag.py` | 글 저장 후 `suggest_tags` tool을 호출해 `post_ai_tags` 저장 |
| `config.py` | `.env` 로딩, LLM·RAG·청킹·패키징 설정 |
| `llm.py` | `chat()`/`embed()` 단일 통로, mock, thinking 제어 |
| `repo.py` | 모든 SQL, DB 연결(WAL/busy_timeout), 마이그레이션, AI 태그 |
| `tags.py` | 태그 정규화 + alias 사전(`TAG_ALIASES`) + alias 그룹 |
| `rag/document.py` | 글/댓글 → `[제목][태그][본문]`, `[글: 제목][댓글 작성자]` |
| `rag/chunker.py` | 운영 청킹: 문단·문장 경계, 마지막 문장 overlap, 강제 분할 |
| `rag/chunkers.py` | 실험용 fixed/semantic/hierarchical 청킹 |
| `rag/tag_eval.py` | 태그 품질 eval 지표(coverage/precision/must_not) |
| `rag/text.py` | LLM 출력의 코드 펜스 제거 |
| `rag/indexer.py` | 글/댓글 → 청크 → 임베딩 → `chunks` 저장, 재인덱싱 |
| `rag/retriever.py` | Dense 청크 점수, 글 단위 대표 top-k, MMR 후보 `search_chunks`, `chunk_index` |
| `rag/grade.py` | 검색 결과 direct/case 분류, 계획 표현 case 강등 |
| `rag/answer.py` | 임계값·grading·패키징·프롬프트·응답 파싱·sources/related/cases |
| `rag/summary.py` | 제목 명시 글 요약(본문/댓글/전체), 범위 밖 섹션 제거 |
| `rag/packaging.py` | 글당 청크 패키징, neighbor window, 예산, single/adaptive/mmr |
| `rag/answer_eval.py` | 답변 eval 결정적 검사(출처·거절·키포인트) |
| `rag/eval.py` | 임계값별 false refusal/answer 스윕 |
| `rag/duplicate_eval.py` | duplicate 점수 분포·threshold sweep |
| `rag/index.py` | 재인덱싱 CLI(`--all`/`--missing`/`--post`) |
| `tools/definitions.py` | `TOOLS` 스키마·handler 연결(SEARCH/WRITING/REPORT) |
| `tools/registry.py` | tool 검증·실행·구조화 에러·호출 로그 |
| `tools/mcp.py` | MCP JSON-RPC adapter (`initialize`/`tools/list`/`tools/call`) |
| `tools/audit.py` | tool 호출 로그 redaction·JSONL rotation |
| `tools/handlers.py` | search/get/duplicate/title/tags/weekly/summary 구현 |
| `tools/errors.py` | `ToolError` |
| `agent/context.py` | tool별 trim + messages global 예산 |
| `agent/types.py` | RouteDecision/ToolCall/Selection dataclass |
| `agent/router.py` | RequestRouter(intent→workflow/agent) + DefaultRouter |
| `agent/evidence.py` | tool 결과 → sources/related/max_score |
| `agent/loop.py` | Agent loop (ledger/context/evidence/run log) |
| `agent/selector.py` | native function calling → Selection |
| `agent/ledger.py` | run-level CallLedger (반복/재시도 판정) |
| `agent/runlog.py` | Agent run JSONL + 최근 100개 + step recorder |
| `agent/workflows.py` | writing_check + post_summary workflow |
| `tools/__init__.py` | tool 패키지 표시 |
| `scripts/eval_retrieval.py` | 검색 평가 CLI(tune/held-out) |
| `scripts/eval_duplicate.py` | duplicate 평가 CLI |
| `scripts/eval_answer.py` | 답변 평가 CLI(결정적 검사 + 수동 리뷰) |
| `scripts/eval_agent.py` | Agent tool 선택·근거·거절 eval |
| `eval/tag_questions.json` | 태그 품질 eval 10문항 |
| `scripts/eval_chunking.py` | 청킹 전략 비교 실험 CLI |
| `scripts/eval_tag.py` | 태그 품질 eval CLI |
| `scripts/check_docs.py` | 문서 링크·함수 카탈로그 검사 |
| `scripts/backfill_ai_tags.py` | 기존 글의 AI 태그 일괄 재생성 |
| `seed/generate.py` | LLM으로 seed 글 배치 생성 |
| `seed/load.py` | seed 날짜 shift, DB 적재, `--reset` |

테스트 파일:

| 파일 | 대상 |
|---|---|
| `tests/conftest.py` | `sys.path`, grading/AI 태그 off, `db`/`client` fixture |
| `tests/test_board_api.py` | 게시판 CRUD·정적 페이지 |
| `tests/test_db.py` | WAL·busy_timeout |
| `tests/test_tags.py` | 태그 정규화·필터 |
| `tests/test_seed_parse.py` | seed 파싱·검증·중복 제거·gateway |
| `tests/test_seed_load.py` | 날짜 shift·적재·reset |
| `tests/test_llm.py` | LLM gateway·mock·L2·no-think |
| `tests/test_rag_text.py` | 문서 변환·청킹·펜스 제거 |
| `tests/test_indexer.py` | 청킹·임베딩·멱등 재인덱싱·마이그레이션 |
| `tests/test_rag.py` | 검색·답변·요약·API·grading |
| `tests/test_grade.py` | direct/case 파싱·설정·계획 강등 |
| `tests/test_packaging.py` | window·single/adaptive·예산·프롬프트 묶기 |
| `tests/test_answer_eval.py` | 답변 eval 검사 함수 |
| `tests/test_tools.py` | tool registry·handler·로그 |
| `tests/test_tools_api.py` | tool HTTP API |
| `tests/test_autotag.py` | AI 태그 생성·저장·검색 필터 |
| `tests/test_boundaries.py` | `flask`/`sqlite3`/`openai` 모듈 경계 |
| `tests/test_docs_check.py` | 문서 링크·함수 카탈로그 검사 |
| `tests/test_eval.py` | 임계값 스윕 |
| `tests/test_eval_data.py` | eval 데이터셋 규모·정합성 |
| `tests/test_tag_eval.py` | 태그 품질 지표 |
| `tests/test_eval_agent.py` | Agent 실패 유형 분류 |

## 1. 요청 흐름

### 글 목록 `GET /api/posts`

```text
app.api_list_posts()
├─ int_arg("limit"/"offset")       범위 클램프
├─ repo.list_posts_filtered(limit, offset, tag, days, keyword)
│  └─ db()                         연결 → commit → close
└─ repo.count_posts(tag)
   ← 200 { posts, total }
```

### 글 상세 `GET /api/posts/<id>`

```text
app.api_get_post(post_id)
└─ repo.get_post(post_id)
   ├─ db()
   └─ comments 조회
   ← 200 post | 404 {"error": "post not found"}
```

### 글 작성 `POST /api/posts` (인덱싱 포함)

```text
app.api_create_post()
├─ 입력 검증                        title/body 필수, tags는 문자열 배열
├─ repo.create_post()
│  ├─ tags.normalize_tags()        trim → # 제거 → 소문자 → alias → 중복 제거 → 최대 5
│  └─ db()
└─ rag.indexer.submit(post_id)     ← 지금은 동기, 나중에 큐 enqueue 자리
   └─ index_post(post_id)
      ├─ repo.get_post(post_id)    글 + 댓글
      ├─ build_chunks(post)
      │  ├─ build_post_text()      [제목][태그][본문]
      │  ├─ chunk_text()           문단·문장 경계, overlap
      │  │  ├─ _sentences()
      │  │  └─ _hard_split()
      │  └─ build_comment_text()   댓글 별도 청크, 15자 미만 제외
      ├─ llm.embed(texts)          bge-m3, L2 정규화
      │  ├─ _get_client()
      │  └─ _l2()
      └─ repo.replace_chunks()     delete + insert (멱등)
   ← 201 post
     인덱싱 실패 시: 로그만 남기고 201 유지 (글은 저장됨)
     AUTO_TAG=1이면 autotag.generate()
       ├─ registry.run("suggest_tags")  LLM 태그 제안 + fallback
       └─ repo.replace_ai_tags()        post_ai_tags 저장
     AI 태그 실패 시: 로그만 남기고 201 유지
```

### 글쓰기 화면 AI 초안·점검

```text
write.html #draft
├─ topic = 제목 || 본문, title/body 힌트
├─ fetch POST /api/tools/compose_draft {arguments:{topic,title,body}}
├─ result.title/body/tags를 입력칸에 채움
└─ 저장은 별도 form submit → POST /api/posts

write.html #check
├─ 제목/본문 확인
├─ fetch POST /api/agent/run {intent:"writing_check", draft}
├─ renderCheck()
│  ├─ duplicate.level/max_score + candidates → 글 링크
│  ├─ titles 버튼 → #title에 반영
│  ├─ tags 버튼 → #tags에 append (중복 제거)
│  └─ tools_failed/status/trace 표시
└─ 저장은 별도 form submit → POST /api/posts
```

- 초안 중 `draftInFlight`로 중복 요청 차단 + 버튼 비활성화
- 점검 중 `checkInFlight`로 중복 요청 차단 + 버튼 비활성화
- 저장 중 `saveInFlight`로 중복 제출 차단

### 댓글 작성 `POST /api/posts/<id>/comments`

```text
app.api_add_comment(post_id)
├─ 입력 검증                        body 필수
├─ repo.add_comment()
│  ├─ 글 존재 확인                  없으면 None
│  └─ db()
└─ rag.indexer.submit(post_id)     댓글 추가로 글 전체 재인덱싱 (멱등)
   ← 201 comment | 404
```

### RAG 질의 `POST /api/rag/ask`

```text
app.api_rag_ask()
├─ 입력 검증                        question 필수
└─ rag.answer.answer_question()
   ├─ summary.answer_post_summary()  제목+요약 의도면 본문/댓글/전체 요약으로 반환
   ├─ rag.retriever.search()
   │  ├─ llm.embed([question])
   │  ├─ _dot(qvec, chunk)          코사인
   │  └─ 글 단위 대표 청크 top-k     dense 최고 점수
   ├─ max_score < MIN_SIMILARITY   → 근거 부족 + related (LLM 호출 없음)
   ├─ RAG_GRADE=on?
   │  ├─ grade.grade_refs()        direct/case 분류 (제목+100자)
   │  ├─ 계획 표현은 case로 강등
   │  ├─ direct 없음 → partial + cases
   │  └─ direct만 남김
   ├─ packaging.package_posts()     대표 청크 + neighbor window
   ├─ build_prompt(packaged)        [참고 N] 아래 여러 청크
   ├─ llm.chat(max_tokens=800)      JSON {"status","used_refs","answer"}
   ├─ _parse_output()               status/used/answer, JSON 폴백
   ├─ status none/used 없음 → insufficient + related/cases
   └─ answer/partial → sources + related + cases
   ← 200 { answer, sources, mode, related, cases, max_score }
     실패 시 502
```

### AI 도우미 자유 질문 (Day 5)

```text
assistant.html #ask
├─ POST /api/agent/run {intent:"auto", question}
├─ router.RequestRouter: auto → agent
├─ AgentLoop: system prompt → tool 선택·실행 반복
├─ Evidence: tool 결과 → sources/related/max_score
└─ renderAgentResult(): answer + tools_used/tools_failed + sources/related/candidates(comment_count)

assistant.html #summarize
└─ POST /api/agent/run {intent:"post_summary", question [, post_id]}
```

- 자유 질문은 Agent `auto`가 tool을 고른다. 날짜·태그 목록은 `search_posts(days/tag/query)`로 처리한다.
- `/api/rag/ask`는 UI가 아니라 RAG 단독 호출·eval용으로 남긴다.

### 청킹 전략 실험 `scripts/eval_chunking.py`

```text
eval_chunking.main()
├─ seed.load.shift_posts()            seed/posts.json 날짜 shift
├─ 임시 SQLite config.DB_PATH + repo.init_db()
└─ 전략별 (fixed/sentence/semantic 0.50·0.60/hierarchical)
   ├─ repo.reset_all()
   ├─ 게시글마다 repo.insert_seed_post()
   ├─ rag.chunker 또는 rag.chunkers로 post/comment 청크 생성
   ├─ llm.embed(chunks) → repo.replace_chunks()
   ├─ evaluate_existing(당시 42문항)        retriever.search, post hit@1/3
   └─ evaluate_long(20문항)            search_chunks, parent 확장 context, phrase 포함
```

- 실험은 임시 DB만 사용하므로 `board.db`를 바꾸지 않는다.
- `rag/chunker.py`가 운영 청킹이고, `rag/chunkers.py`는 실험용 전략이다.
- 결과와 결정은 [ADR-0038](adr/0038-chunking-strategy-experiment.md)에 기록한다.

### Agent 실행 `POST /api/agent/run` (Day 5)

```text
app.api_agent_run()
├─ 입력 검증                        writing_check가 아니면 question 필수
└─ app.run_agent(payload)
   └─ agent.loop.AgentLoop.run()
      ├─ router.RequestRouter.route()
      │  ├─ intent=writing_check + draft → workflow, max_steps=3
      │  ├─ intent=post_summary + question → workflow, max_steps=2
      │  └─ 그 외 → agent route (default model)
      ├─ workflow route
      │  ├─ workflows.run_writing_check()
      │  │  ├─ detect_duplicate(title, body)   임베딩/threshold, LLM 없음
      │  │  ├─ suggest_title(body)             LLM
      │  │  ├─ suggest_tags(title, body)       LLM/기존 태그 fallback
      │  │  ├─ runlog.StepRecorder.record()    step 1~3 요약
      │  │  └─ { duplicate, titles, tags } 조립
      │  │     status=answer/partial(tool 실패 일부)/error(전부 실패)
      │  └─ workflows.run_post_summary()
      │     ├─ post_id 있음 → summarize_thread → answer
      │     └─ post_id 없음 → search_posts(query, limit=5)
      │        ├─ 후보 점수 차이 < RAG_MARGIN → needs_choice + candidates
      │        └─ 후보 1개/명확한 top1 → summarize_thread → answer
      └─ agent route
         ├─ system prompt + user question
         ├─ context.apply_budget()       global 24000자, 오래된 tool stub
         ├─ selector.LlmToolSelector.select/finalize
         ├─ ledger.CallLedger.check()
         │  ├─ 성공 반복 → 실행 없이 finalize, stop_reason=repeated_call
         │  ├─ 오류 1회 → 재시도 허용
         │  └─ 오류 2회 → 실행 없이 finalize
         ├─ tools.registry.run(trace_id, step)  tool 검증·실행, 호출 로그 연결
         ├─ evidence.Evidence.add()      search/get/summary → 근거 수집
         ├─ context.limit_tool_result()   tool별 8000자
         └─ MAX_STEPS까지 반복, 마지막 호출은 tool 없이 finalize
            ├─ 근거 없음 → insufficient 고정 문구
            └─ 근거 있음 → answer/partial + sources/related/max_score
      └─ runlog.write()                  run 1줄 JSONL + 메모리 tail
   ← 200 공통 envelope | 400 입력 오류 | 501 미구현 route | 502 agent 실패
```

- workflow의 `steps=3`은 LLM 호출 수가 아니라 고정 tool 단계 수다. LLM loop를 타지 않는다.
- `post_summary`의 `needs_choice`는 `status=partial`, `stop_reason=needs_choice`, `can_continue=true`로 반환한다. 후보를 고른 뒤 `post_id`를 붙여 다시 호출한다.
- 공통 envelope: `trace_id`, `status`, `route`, `workflow`, `result`, `tools_used`, `tools_failed`, `stop_reason`, `can_continue`, `steps`, `elapsed_ms`, `error`.
- run 로그는 답변·본문 원문을 저장하지 않는다. `args_summary`는 길이/해시, tool 결과는 키/개수만 남긴다.
- 일반 Agent 답변의 `sources`/`related`는 tool 결과에서 채운다. 근거가 없으면 LLM 답변을 버리고 `insufficient` 고정 문구를 쓴다.
- `search_posts`의 `snippet`은 160자 미리보기다. `요약`은 `summarize_thread`를 호출한 글에만 쓴다.
- `mode=search` 결과는 top1 대비 `AGENT_SEARCH_MARGIN`(기본 0.15) 미만을 tool 단계에서 제외한다.

### Agent run 로그 `GET /api/agent/runs`

```text
app.api_agent_runs()
└─ runlog.recent(limit, trace_id)
   ├─ 메모리 deque(최근 100 run), 최신순
   ├─ trace_id가 있으면 해당 run만 필터
   └─ limit 1~100 (기본 20)
```

### Tool 목록 `GET /api/tools`

```text
app.api_list_tools()
└─ registry.list_tools()
   ← 200 { tools: [{name, description, inputSchema}] }
```

### Tool 실행 `POST /api/tools/<name>`

```text
app.api_run_tool(name)
├─ JSON에서 arguments 추출
└─ registry.run(name, arguments)
   ├─ TOOLS[name] 확인               없으면 UNKNOWN_TOOL
   ├─ validate_arguments()           필수·타입·범위·미지 인자 + allowed
   ├─ handler(args)
   │  ├─ search_posts → retriever.search(tag, days, keyword, include_ai_tags)
   │  ├─ get_post → repo.get_post()
   │  ├─ detect_duplicate → retriever.search() + config.DUPLICATE_THRESHOLD
   │  ├─ suggest_title → llm.chat() + _parse_titles()
   │  ├─ suggest_tags → llm.chat() + normalize_tags() / fallback
   │  ├─ weekly_report → repo.weekly_stats()
   │  ├─ summarize_thread → summary.summarize(scope)
   │  └─ compose_draft → search_posts → get_post → llm.chat → suggest_tags
   ├─ ToolError → {ok:false, error:{code,message,details}}
   ├─ LLMError → LLM_FAILED
   ├─ 예외 → TOOL_FAILED
   └─ _log_call()                    deque(100) + stdout
   ← 200 {ok:true,result} | 400/404/502 {ok:false,error}
```

### Tool 로그 `GET /api/tools/logs`

```text
app.api_tool_logs(trace_id?)
└─ registry.call_log(trace_id)
   ├─ deque(100)에서 조회
   └─ trace_id가 있으면 해당 실행만 필터
```

- `registry._log_call()`이 `audit.redact_arguments()`와 `audit.result_summary()`로 로그를 만든다.
- 같은 로그를 stdout과 `LOG_PATH` JSONL에 쓴다.
- JSONL은 `LOG_MAX_BYTES`/`LOG_BACKUP_COUNT`로 rotation한다.

### MCP `POST /mcp`

```text
app.mcp_endpoint()
├─ JSON parse 실패 → 400 {-32700}
├─ mcp.handle(payload)
│  ├─ initialize → protocolVersion/capabilities/serverInfo
│  ├─ tools/list → registry.list_tools()
│  ├─ tools/call → registry.run(name, arguments)
│  │  ├─ content: JSON text
│  │  ├─ structuredContent: {ok, tool, result|error}
│  │  └─ isError: not ok
│  ├─ notification → None (204)
│  ├─ unknown method → -32601
│  └─ invalid params/unknown tool → -32602
└─ 200 JSON-RPC / 204 notification
```

### Tool 로그 `GET /api/tools/logs`

```text
app.api_tool_logs()
└─ registry.call_log()
   ← 200 { calls: [{at, tool, arguments, ok, error, duration_ms}] }
```

## 2. 배치 흐름

### 재인덱싱 CLI

```text
python -m rag.index --all --missing --post <id>
└─ rag.index.main()
   ├─ repo.init_db()
   ├─ indexer.index_post(id)        --post
   └─ indexer.index_all(missing_only)
      ├─ repo.list_post_ids()
      └─ repo.count_chunks()        missing 판정
```

### seed 생성

```text
python seed/generate.py --count 30 --batch 5
└─ seed.generate.main()
   ├─ llm.chat()                     배치 요청 (temperature=0.9)
   ├─ text.strip_fences()           ```json 펜스 제거 (rag/text.py)
   ├─ parse_json_array()            앞뒤 설명이 섞여도 배열 추출 (strict=False)
   ├─ validate()                    빈 값 제거, 태그 5·댓글 2 상한, 댓글 날짜 보정
   ├─ dedupe_by_title()
   └─ seed/posts.json 쓰기
```

### seed 적재

```text
python seed/load.py --reset
└─ seed.load.main()
   ├─ parse_dt()                    ISO → UTC datetime
   ├─ _check_year()                 2000~2100 밖이면 제목 포함 에러
   ├─ shift_posts()                 max(created_at)을 now로 이동, 간격 보존
   ├─ repo.init_db()
   └─ load_posts()
      ├─ repo.reset_all()           --reset
      ├─ repo.title_exists()        중복 건너뜀
      └─ repo.insert_seed_post()    태그 정규화, _created_at 사용
```

### 문서 검사

```text
python scripts/check_docs.py
└─ check_docs.main()
   ├─ defined_functions()          AST → {모듈.함수: 파일:줄}
   ├─ catalog_entries()            문서 표 행 → (모듈, 함수)
   ├─ compare()                    누락 / 초과 (경로 포함 키)
   └─ link_problems()              README·GLOSSARY·docs 상대 링크
      문제가 있으면 exit 1
```

## 3. 함수 카탈로그

### `app.py`

| 함수 | 입력 | 출력 | 호출 |
|---|---|---|---|
| `app.err(message, status)` | 메시지, 코드 | `(json, status)` | — |
| `app.int_arg(name, default, lo, hi)` | 쿼리 이름 | 클램프된 정수 | — |
| `app.index()` | — | `index.html` | — |
| `app.api_list_posts()` | 쿼리 | 200 `{posts,total}` | `int_arg`, `repo.list_posts`, `repo.count_posts` |
| `app.api_get_post(post_id)` | 경로 | 200 글 / 404 | `repo.get_post` |
| `app.api_create_post()` | JSON | 201 글 / 400 | `repo.create_post`, `indexer.submit` |
| `app.api_add_comment(post_id)` | JSON | 201 댓글 / 400·404 | `repo.add_comment`, `indexer.submit` |
| `app.run_agent(payload)` | JSON | Agent envelope | `AgentLoop.run` |
| `app.api_list_tools()` | — | 200 tool 목록 | `registry.list_tools` |
| `app.api_tool_logs()` | 쿼리(`trace_id`) | 200 호출 로그 | `registry.call_log(trace_id)` |
| `app.api_run_tool(name)` | 경로·JSON | 200 / 400·404·500·502 | `registry.run` |
| `app.mcp_endpoint()` | JSON-RPC | 200 / 204 / 400 | `mcp.handle`, `POST /mcp` |
| `app.api_rag_ask()` | JSON | 200 답변 / 400·502 | `answer.answer_question` |
| `app.api_agent_run()` | JSON | 200 envelope / 400·501·502 | `run_agent` |
| `app.api_agent_runs()` | 쿼리(`limit`, `trace_id`) | 200 run 목록 | `runlog.recent` |
| `app.main()` | — | 서버 실행 | `repo.init_db`, `app.run(5001)` |

### `repo.py`

| 함수 | 입력 | 출력 | 비고 |
|---|---|---|---|
| `repo.db()` | — | contextmanager | busy_timeout 10s, commit/close, FK on |
| `repo.init_db()` | — | — | WAL + 스키마 + `source_type`/`comment_id` 마이그레이션 |
| `repo.now()` | — | ISO UTC | — |
| `repo._post(row)` | Row | dict | tags JSON 파싱 |
| `repo.list_posts_filtered(limit, offset, tag, days, include_ai_tags, keyword)` | 필터 | 글 목록 | 최신순, 태그·기간·키워드, 태그는 alias 그룹 IN |
| `repo.list_posts(limit, offset, tag)` | 정수, 태그 | 글 목록 | `list_posts_filtered` 위임 |
| `repo.tag_counts()` | — | `Counter` | 작성자 태그 빈도, alias는 canonical로 합산 |
| `repo.count_posts(tag)` | 태그 | 정수 | 태그 정규화 + alias 그룹 IN |
| `repo.get_post(post_id)` | ID | 글+댓글 / None | — |
| `repo.create_post(title, body, author, tags)` | 글 | dict | 태그 정규화 |
| `repo.title_exists(title)` | 제목 | bool | seed 중복 판정 |
| `repo.add_comment(post_id, author, body)` | 댓글 | dict / None | 글 없으면 None |
| `repo.replace_chunks(post_id, chunks)` | 청크 | — | delete+insert, 멱등 |
| `repo.all_chunks(tag, days, include_ai_tags, keyword)` | 태그·기간·키워드 | 청크 목록 | 작성자/AI 태그(alias 그룹), 기간, title/body 포함 |
| `repo.chunks_for_post(post_id)` | 글 ID | 청크 목록 | chunk_index 순 |
| `repo.weekly_stats(days)` | 기간 | 글·댓글 수, top tags | `Counter` |
| `repo.replace_ai_tags(post_id, tags, model)` | 글·태그 | — | delete+insert, 정규화 |
| `repo.ai_tags_for(post_id)` | 글 ID | AI 태그 목록 | 삽입 순서 |
| `repo.count_chunks(post_id)` | ID | 정수 | missing 판정 |
| `repo.list_post_ids()` | — | ID 목록 | 최신순 |
| `repo.reset_all()` | — | — | 글·댓글·청크·AI 태그 삭제 |
| `repo.insert_seed_post(post)` | seed 항목 | 글 ID | 태그 정규화, `_created_at` 우선 |

### `llm.py`

| 함수 | 입력 | 출력 | 비고 |
|---|---|---|---|
| `llm._get_client()` | — | OpenAI 클라이언트 | lazy, `base_url` 교체 지점 |
| `llm._call(fn, *args, **kwargs)` | provider 호출 | 응답 / `LLMError` | `OpenAIError`를 `LLMError`로 정규화 |
| `llm._l2(vec)` | 벡터 | 정규화 벡터 | — |
| `llm._mock_vector(text)` | 텍스트 | 16차원 벡터 | 결정적, `MOCK_LLM=1` |
| `llm.embed(texts, model)` | 텍스트 목록 | 벡터 목록 | mock 또는 원격, L2 |
| `llm.chat(messages, model, **kw)` | 메시지 | 텍스트 | `model="default"`는 `config.LLM_MODEL`, `LLM_NO_THINK=1`이면 `reasoning_effort="none"` |
| `llm._assistant_message(message)` | API message | dict | `tool_calls` 정규화 |
| `llm.chat_tools(messages, tools, model, allow_tools)` | 메시지·tool schema | assistant message | native function calling, `default` 모델 해석 |

### `rag/` · `tags.py`

| 함수 | 입력 | 출력 | 비고 |
|---|---|---|---|
| `tags.normalize_tags(tags)` | 태그 목록 | 정규화 목록 | 기본 정규화 → alias → 최대 5 |
| `tags.tag_variants(tag)` | 태그 | alias 그룹 목록 | canonical + 같은 canonical을 가리키는 alias |
| `document.build_post_text(post)` | 글 | `[제목][태그][본문]` | — |
| `document.build_comment_text(post, comment)` | 글·댓글 | 텍스트 / None | 15자 미만 None |
| `chunker.split_sentences(text)` | 텍스트 | 문장 목록 | 문단 → 문장 |
| `chunker.hard_split(text, max_len)` | 텍스트 | 조각 목록 | 긴 문장 강제 분할 |
| `chunker.chunk_text(text, target, max_len, overlap)` | 텍스트 | 청크 목록 | 짧으면 1청크 |
| `grade.enabled()` | — | bool | RAG_GRADE/모델 위치 |
| `grade._format(question, results)` | 질문·결과 | 분류 프롬프트 | 제목+100자 |
| `grade._valid(values, n)` | 값 목록 | 인덱스 목록 | "참고 1" 파싱 |
| `grade._parse(raw, n)` | LLM 출력 | `(direct, case)` | 실패 시 전체 direct |
| `grade._demote_plans(direct, case, results)` | 인덱스 | 조정 인덱스 | 계획 표현 강등 |
| `grade.grade_refs(question, results, chat_fn)` | 질문·결과 | `{direct, case}` | 분류 콜 |
| `indexer._chunks_for(text, source_type, comment_id)` | 텍스트 | 청크 dict 목록 | — |
| `indexer.build_chunks(post)` | 글+댓글 | 청크 dict 목록 | post + comment |
| `indexer.index_post(post_id)` | ID | 청크 수 | 없으면 `ValueError` |
| `indexer.index_all(missing_only)` | bool | 총 청크 수 | — |
| `indexer.submit(post_id)` | ID | 청크 수 | 동기, 큐 교체 지점 |
| `retriever._dot(a, b)` | 벡터 2개 | 유사도 | L2 정규화 가정 |
| `retriever.search(question, k, embed_fn, tag, days, include_ai_tags, keyword)` | 질문 | 글 단위 결과 | Dense 단일 순위, 생성일·태그·comment_count 포함 |
| `retriever.search_chunks(question, k, embed_fn, ...)` | 질문 | 청크 후보 + vector | MMR용 |
| `retriever.group_posts(chunks, k)` | 청크 목록 | 글 단위 결과 | 글별 최고 점수 |
| `answer.build_prompt(question, results)` | 질문·결과 | 프롬프트 | 글 + 청크 묶음 |
| `text.strip_fences(text)` | 텍스트 | 텍스트 | ```json 제거 |
| `answer._parse_output(raw)` | LLM 출력 | `(status, used_refs, answer)` | JSON → 정규식 폴백 |
| `answer._related(results)` | 결과 | related 목록 | 점수·snippet |
| `answer._insufficient(answer, max_score, related, cases)` | 답변·점수·관련 | 응답 dict | sources=[] |
| `answer.answer_question(question, ..., trace)` | 질문 | `{answer, sources, mode, related, cases, max_score}` | 임계값·grading·packaging |

### `rag/packaging.py`

| 함수 | 입력 | 출력 | 비고 |
|---|---|---|---|
| `packaging._best_chunk(chunks, post)` | 청크·글 | 대표 청크 / None | chunk_index 일치 |
| `packaging.window_chunks(chunks, best_index, ...)` | 청크·인덱스 | window 청크 | ±radius, source_type 유지 |
| `packaging.package_posts(posts, ...)` | 글 목록 | 글+chunks | margin/budget/max_chunks |
| `packaging._dot(a, b)` | 벡터 2개 | 유사도 | MMR 중복 계산 |
| `packaging.package_mmr(candidates, k, lam, budget)` | 청크 후보 | 글+chunks | MMR 선택, `RAG_MMR_CHUNKS` |
| `eval.sweep(rows, thresholds)` | 평가 행 | 임계값별 오류 수 | — |

### `agent/context.py`

| 함수 | 입력 | 출력 | 비고 |
|---|---|---|---|
| `context._serialize(value)` | 값 | JSON text | 길이 계산 |
| `context.trim_text(text, max_chars)` | 텍스트·한도 | `(trimmed, truncated)` | 문장/줄 경계 우선, `…` |
| `context._shrink_strings(value, max_chars)` | 값·한도 | 값 | 긴 문자열 재귀 축소 |
| `context._trim_get_post(result, max_chars)` | 결과·한도 | `(limited, meta)` | body/comments 예산 |
| `context.limit_tool_result(name, result, max_chars)` | tool·결과 | `(limited, meta)` | tool별 8000자 진입점 |
| `context._message_chars(messages)` | messages | 글자 수 | global 예산 계산 |
| `context._tool_payload(message)` | tool 메시지 | dict | content JSON 파싱 |
| `context._tool_stub(message)` | tool 메시지 | stub 메시지 | tool/post_ids/summary만 유지 |
| `context.apply_budget(messages, max_chars)` | messages·한도 | `(messages, meta)` | global 24000자, 오래된 tool부터 제거 |

### `agent/ledger.py`

| 함수 | 입력 | 출력 | 비고 |
|---|---|---|---|
| `ledger._canonical_value(value, key)` | 값·키 | 정규화 값 | key 정렬, 공백 축약, 검색 키 casefold |
| `ledger.canonical_args(arguments)` | tool args | canonical JSON | `(tool, args)` key 재료 |
| `ledger._result_hash(result)` | tool 결과 | 16자 hash | `possible_exhaustion` 보조 신호 |

### `agent/runlog.py`

| 함수 | 입력 | 출력 | 비고 |
|---|---|---|---|
| `runlog._rotate(path, backups)` | 경로·백업 수 | — | JSONL rotation |
| `runlog.write(entry)` | run 요약 | 저장된 entry | 메모리 deque(100) + JSONL, OSError 무시 |
| `runlog.recent(limit, trace_id)` | 한도·trace | run 목록 | 최신순 |
| `runlog.clear()` | — | — | 테스트/재시작용 메모리 초기화 |

### `rag/chunkers.py` (실험용)

| 함수 | 입력 | 출력 | 비고 |
|---|---|---|---|
| `chunkers._normalize(vec)` | 벡터 | 단위 벡터 | cosine용 |
| `chunkers._mean_vector(vectors)` | 벡터 목록 | 평균 단위 벡터 | semantic 현재 청크 중심 |
| `chunkers.fixed_chunks(text, size, overlap)` | 텍스트·크기 | 청크 목록 | 글자 고정, 경계 무시 |
| `chunkers.semantic_chunks(text, target, max_len, min_size, threshold, overlap, embed_fn)` | 텍스트·설정 | 청크 목록 | 문장 임베딩 유사도로 분할 |
| `chunkers.hierarchical_chunks(text, child_target, child_max, child_overlap, parent_target, parent_max)` | 텍스트·설정 | `{parents, children}` | child → parent_index |

### `rag/tag_eval.py`

| 함수 | 입력 | 출력 | 비고 |
|---|---|---|---|
| `tag_eval.evaluate_tags(case, result)` | 기대/허용/must_not·태그 결과 | 지표 dict | alias 정규화 후 coverage·precision·must_not |
| `tag_eval.summarize(rows)` | 지표 목록 | 요약 dict | full·평균·위반·source 집계 |

### `rag/duplicate_eval.py`

| 함수 | 입력 | 출력 | 비고 |
|---|---|---|---|
| `duplicate_eval.load_pairs(path)` | 경로 | 쌍 목록 | JSON |
| `duplicate_eval.score_pair(pair, k, search_fn)` | 쌍 | 점수 row | `max_score`, `expected_hit` |
| `duplicate_eval.summarize(rows)` | row 목록 | label별 분포 | min/median/max |
| `duplicate_eval.sweep(rows, thresholds)` | rows·thresholds | 지표 목록 | precision/recall/f1 |

### `scripts/eval_duplicate.py`

| 함수 | 입력 | 출력 | 비고 |
|---|---|---|---|
| `eval_duplicate._print_distribution(summary)` | 분포 | — | label별 표 |
| `eval_duplicate._print_hits(rows)` | rows | — | expected hit/miss |
| `eval_duplicate._print_sweep(rows)` | rows | — | threshold 표 |
| `eval_duplicate.main()` | — | — | CLI |

### `agent/` (Day 5)

| 구성 | 역할 | 비고 |
|---|---|---|
| `agent.types.RouteDecision` | route/workflow/model/max_steps 결정 | default는 agent/default/5 |
| `agent.types.ToolCall` | tool 이름·args·call id | — |
| `agent.types.Selection` | 다음 tool calls 또는 final | assistant_message 포함 가능 |
| `agent.router.DefaultRouter` | 요청당 1회 default route | workflow/model router는 이후 |
| `agent.loop.AgentLoop` | selector→executor→messages 반복 | ledger, context, evidence, run log |
| `agent.evidence.Evidence` | tool 결과 | sources/related/max_score | search/get/summary 근거 수집 |
| `agent.router.RequestRouter` | intent/draft → workflow/agent | writing_check/post_summary |
| `agent.ledger.CallLedger` | `(tool, canonical args)` 상태 | execute/skip/finalize | 성공 반복 skip, 오류 1회 재시도 |
| `agent.runlog.StepRecorder` | tool 호출 1건 | step 요약 | args는 redaction |
| `workflows.run_writing_check(draft, executor, trace_id, recorder)` | draft | writing_check envelope | duplicate/title/tags |
| `workflows.run_post_summary(question, post_id, executor, trace_id, recorder)` | 질문·post_id | post_summary envelope | 후보 검색/needs_choice/요약, 후보에 comment_count |

### `autotag.py`

| 함수 | 입력 | 출력 | 비고 |
|---|---|---|---|
| `autotag.generate(post)` | 글 | 태그 목록 / None | `suggest_tags` 호출, fallback 재사용 후 `post_ai_tags` 저장 |

### `tools/`

`tools/definitions.py`는 함수가 아니라 `TOOLS` 스키마/핸들러 연결이다. `registry`가 `TOOLS`를 import한다.

| 함수 | 입력 | 출력 | 비고 |
|---|---|---|---|
| `registry.list_tools()` | — | tool 정의 목록 | handler 제외, `inputSchema` |
| `registry.openai_tools()` | — | OpenAI tool 목록 | native function calling용 변환 |
| `registry._validate_value(name, spec, value)` | 필드·스펙·값 | 검증된 값 | 타입·길이·범위 |
| `registry.validate_arguments(schema, arguments)` | 스키마·인자 | 정리된 인자 | 필수·미지 인자, allowed 안내 |
| `registry._log_call(name, arguments, response, code, started, trace_id, step)` | 호출 정보 | — | deque(100) + stdout + JSONL |
| `registry.run(name, arguments, trace_id, step)` | 이름·인자 | `{ok, tool, result\|error}` | 검증·실행·로그 |
| `registry.call_log(trace_id)` | trace_id | 호출 목록 | 복사본, trace 필터 |
| `registry.clear_call_log()` | — | — | 테스트용 |
| `mcp.list_tools()` | — | `{tools: [...]}` | MCP `tools/list` |
| `mcp.call_tool(name, arguments)` | 이름·인자 | CallToolResult | `content`+`structuredContent`+`isError` |
| `mcp._result(request_id, result)` | id·결과 | JSON-RPC 응답 | 성공 |
| `mcp._error(request_id, code, message, data)` | id·코드 | JSON-RPC 에러 | 실패 |
| `mcp.handle(payload)` | JSON-RPC 요청 | 응답 / None | initialize·tools/list·tools/call |
| `audit._hash(value)` | 문자열 | 16자 해시 | 원문 대신 |
| `audit.redact_arguments(name, arguments)` | tool·인자 | redacted 인자 | 길이·해시, safe key만 값 |
| `audit.result_summary(response)` | 응답 | `result_keys`/`result_count` | 결과 본문 제외 |
| `audit._rotate(path, backups)` | 경로·개수 | — | `.1`~`.N` 교체 |
| `audit.write(entry)` | 로그 항목 | — | JSONL append + rotation |
| `handlers._candidate(result)` | 검색 결과 | 요약 dict | snippet 160자, comment_count 포함 |
| `handlers._duplicate_level(max_score)` | 점수 | duplicate/similar/none | 임계값 2개 |
| `handlers._contains_tag(text, tag)` | 텍스트·태그 | bool | ASCII 경계, 한글 substring |
| `handlers._fallback_tags(title, body, limit)` | 제목·본문 | 태그 목록 | 기존 태그 빈도 매칭 |
| `handlers.search_posts(args)` | query(선택)·keyword·tag·days·include_ai_tags·limit | mode·결과 목록 | query 있으면 `retriever.search`, 없으면 `repo.list_posts_filtered`. search mode는 top1-margin 미만 제외 |
| `handlers.get_post(args)` | post_id | 글+댓글 | 없으면 `POST_NOT_FOUND` |
| `handlers.detect_duplicate(args)` | 제목·본문 | level·후보 | 0.75/0.70 3단계 |
| `handlers._parse_tags(raw)` | LLM 출력 | 태그 목록 | JSON/배열 |
| `handlers.suggest_tags(args)` | 제목·본문 | `tags`, `source` | LLM 실패 시 기존 태그 fallback |
| `handlers._parse_draft(raw)` | LLM 출력 | `(title, body)` | JSON 검증, 200/5000자 상한 |
| `handlers.compose_draft(args)` | topic·title·body | `{title, body, tags}` | search→get→LLM→suggest_tags, 저장 안 함 |
| `handlers._parse_titles(raw)` | LLM 출력 | 제목 목록 | JSON/배열, 중복 제거 |
| `handlers.suggest_title(args)` | 본문·제목 | 제목 후보 | `llm.chat` |
| `handlers.weekly_report(args)` | 기간 | 주간 집계 | `repo.weekly_stats` |
| `handlers.summarize_thread(args)` | post_id·scope | 요약 | `summary.summarize` |

### `rag/summary.py`

| 함수 | 입력 | 출력 | 비고 |
|---|---|---|---|
| `summary._normalize(text)` | 텍스트 | 정규화 텍스트 | 소문자·구두점 제거 |
| `summary.find_named_post(question)` | 질문 | 글 / None | 제목이 질문에 포함된 가장 긴 글 |
| `summary._comments_text(post)` | 글 | 댓글 텍스트 | 작성자 prefix |
| `summary._section(text, label)` | 텍스트·라벨 | 섹션 본문 / None | `[라벨 ...]` 추출 |
| `summary._strip_scope_sections(text, scope)` | 텍스트·범위 | 범위 밖 섹션 제거 | comments·post |
| `summary._scope_from_question(q)` | 질문 | post/comments/all | 명시 단어로 범위 결정 |
| `summary.summarize(post, scope, chat_fn)` | 글·범위 | 요약 | 본문/댓글/전체 |
| `summary._response(post, answer, scope)` | 글·요약 | RAG 응답 dict | sources=해당 글 |
| `summary.scope_from_question(question)` | 질문 | post/comments/all | 명시 단어로 범위 결정 |
| `summary.answer_post_summary(question, chat_fn)` | 질문 | 응답 / None | 제목+요약 의도일 때만 |

### `rag/answer_eval.py`

| 함수 | 입력 | 출력 | 비고 |
|---|---|---|---|
| `answer_eval._titles(items)` | 결과 목록 | 제목 목록 | — |
| `answer_eval.check_source(case, result)` | 케이스·응답 | bool / None | 출처·related 비교 |
| `answer_eval.check_refusal(case, result)` | 케이스·응답 | bool | 무관/관련/답변 |
| `answer_eval.count_phrases(text, phrases)` | 텍스트·문구 | `(hit, total, missing)` | substring |
| `answer_eval.evaluate_case(case, result, contexts)` | 케이스·응답 | 검사 dict | 리뷰 필요 여부 |

`ToolError(code, message, details)`는 `tools/errors.py`에 있다. registry가 이 예외를 `{ok:false, error}`로 바꾼다.

### `seed/`

| 함수 | 입력 | 출력 | 비고 |
|---|---|---|---|
| `generate.parse_json_array(text)` | 텍스트 | 배열 | `strict=False` |
| `generate._one_hour_after(value)` | ISO | ISO | 댓글 날짜 보정 |
| `generate.validate(items)` | 항목 목록 | 정제 목록 | 빈 값 제거, 상한 |
| `generate.dedupe_by_title(items)` | 항목 목록 | 중복 제거 | — |
| `load.parse_dt(value)` | ISO | datetime | tz 없으면 UTC |
| `load._check_year(dt, label)` | datetime | — | 범위 밖 `ValueError` |
| `load.shift_posts(posts, now)` | seed 목록 | `_created_at` 부여 | 간격 보존 |
| `load.load_posts(posts, reset)` | 목록, bool | `(inserted, skipped)` | 중복 건너뜀 |

### 스크립트 엔트리

| 함수 | 입력 | 출력 | 호출 |
|---|---|---|---|
| `index.main()` (`rag/index.py`) | argparse | stdout | `repo.init_db`, `indexer.index_post`, `indexer.index_all` |
| `generate.main()` (`seed/generate.py`) | argparse | `posts.json` | `llm.chat`, `text.strip_fences`, `parse_json_array`, `validate`, `dedupe_by_title` |
| `load.main()` (`seed/load.py`) | argparse | stdout | `parse_dt`, `_check_year`, `shift_posts`, `repo.init_db`, `load_posts` |
| `eval_retrieval.main()` (`scripts/`) | — | stdout | `retriever.search`, `sweep` |
| `check_docs.main()` (`scripts/`) | — | stdout, exit 1 | `defined_functions`, `catalog_entries`, `compare`, `link_problems`, `check` |
| `backfill_ai_tags.main()` (`scripts/`) | — | stdout | `repo.init_db`, `repo.list_post_ids`, `autotag.generate` |
| `eval_answer.main()` (`scripts/`) | — | stdout | `answer.answer_question`, `retriever.search`, `answer_eval.evaluate_case` |
| `eval_answer._mark(value)` | bool/None | `OK`/`FAIL`/`-` | 표 출력 |
| `eval_agent.main()` (`scripts/`) | — | stdout, exit 1 | `app.run_agent`, `_check` |
| `eval_agent._check(case, result)` | case·result | checks dict | tools/status/sources/evidence |
| `eval_agent.classify_failures(checks, error)` | checks·error | 실패 유형 목록 | tool_selection/status/source/evidence/exception |
| `eval_chunking.main()` (`scripts/`) | — | stdout | 임시 DB, 전략별 `build_index`, eval |
| `eval_chunking._split(strategy, text, embed_fn)` | 전략·텍스트 | `{chunks, parents, parent_indices}` | 전략 디스패치 |
| `eval_chunking.build_index(strategy, posts)` | 전략·seed | 통계·parent_map | 임시 DB 인덱싱 |
| `eval_chunking.evaluate_existing(cases)` | 당시 42문항 | post-level 지표 | hit@1/3, unrelated |
| `eval_chunking._context(results, parent_map, budget)` | 상위 결과 | context 텍스트 | hierarchical parent 확장 |
| `eval_chunking.evaluate_long(cases, parent_map)` | 20문항 | chunk/context 지표 | phrase 포함 여부 |
| `eval_tag.main()` (`scripts/`) | — | stdout | `registry.run("suggest_tags")`, `tag_eval.evaluate_tags` |

### 검사 도구

| 함수 | 입력 | 출력 | 비고 |
|---|---|---|---|
| `check_docs.defined_functions()` | — | `{모듈.함수: 위치}` | AST, 최상위 함수 |
| `check_docs.catalog_entries(text)` | 문서 텍스트 | `(모듈, 함수)` 집합 | 표 행만 |
| `check_docs.compare(defined, documented)` | 키 집합 | `(누락, 초과)` | `모듈.함수` 키 |
| `check_docs.link_problems()` | — | 문제 목록 | 상대 링크 |
| `check_docs.check()` | — | 문제 목록 | 함수 + 링크 |

## 4. 호출 그래프

```mermaid
flowchart TD
  A[app.api_create_post] --> B[repo.create_post]
  B --> C[tags.normalize_tags]
  A --> D[indexer.submit]
  D --> E[indexer.index_post]
  E --> F[repo.get_post]
  E --> G[indexer.build_chunks]
  G --> H[document.build_post_text]
  G --> I[chunker.chunk_text]
  G --> J[document.build_comment_text]
  E --> K[llm.embed]
  E --> L[repo.replace_chunks]
```

## 5. 문서 갱신 규칙

| 바뀐 것 | 함께 갱신할 문서 |
|---|---|
| 함수 시그니처·호출 관계 | 이 문서(`function_flow.md`) |
| API·데이터 모델·범위 | `design.md`, `README.md` |
| 모듈·레이어 구조 | `architecture.md` |
| 테스트 수·검증 결과 | `verification.md`, `README.md` |
| 설계 결정 | `adr/` (기존 ADR 상태 변경 또는 새 ADR) |
| 새 용어 | `GLOSSARY.md` |

커밋 전에 **문서 간 링크와 수치**(테스트 개수, 청크 수)가 서로 맞는지 확인한다.
