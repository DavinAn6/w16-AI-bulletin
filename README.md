# AI 게시판 도우미

크래프톤 정글 Week 16 개인 과제. 학습 게시판을 만들고, 그 데이터를 근거로 답하는 AI 도우미(RAG, MCP, Agent)를 붙인다.

게시판은 AI 기능의 데이터 원천이 되도록 단순하게 유지한다. 목표는 게시판 자체가 아니라 RAG·MCP·Agent의 원리를 직접 구현하는 것이다.

## 진행 상황

| 단계 | 내용 | 상태 |
|---|---|---|
| Day 1 | 게시판 (목록·상세·작성·댓글·태그 필터) | 완료 |
| Day 2 | LLM 단일 통로, 문서 변환, 청킹, 임베딩, 인덱싱 | 완료 |
| Day 3 | RAG 검색 + 답변 + 출처 + 근거 부족 응답 | 완료 |
| Day 4 | MCP Tool 3개 이상 + 검증/에러/로그 | 완료 |
| Day 5 | Agent 루프 + 통합 시나리오 | 완료 |

## 기술 스택

| 영역 | 기술 |
|---|---|
| Language | Python 3.14 |
| Backend | Flask |
| Frontend | HTML, CSS, JavaScript (fetch) |
| Database | SQLite (`sqlite3`, ORM 없이 SQL, WAL) |
| LLM | Ollama `qwen3:8b` (개발) / Gemini (전환 가능) |
| Embedding | `bge-m3` (1024차원) |
| 검색 | Dense (코사인) |
| Tool | in-process registry + MCP adapter (8개) |
| Test | pytest (386개) |

## 실행

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

cp .env.example .env

# 로컬 모델 (최초 1회, 약 6.4GB)
ollama pull qwen3:8b
ollama pull bge-m3

# seed 적재 + 인덱싱
.venv/bin/python seed/load.py --reset
.venv/bin/python -m rag.index --all
.venv/bin/python scripts/backfill_ai_tags.py

# 실행
.venv/bin/python app.py
```

접속: **http://localhost:5001**

### 실행 함정

- **macOS는 5000 포트를 AirPlay 수신기가 점유**한다. `localhost:5000`이 "액세스 거부"면 5001을 쓴다.
- `seed/load.py --reset`은 기존 글/댓글/청크를 지운다.
- `seed/generate.py`는 `seed/posts.json`을 덮어쓴다. 검수한 파일은 백업한다.
- `board.db`, `.venv`, `.env`는 Git에 올리지 않는다.

## 테스트

```bash
.venv/bin/pytest -q     # 386 passed
```

테스트마다 임시 SQLite 파일을 쓰고 끝나면 사라진다. 실제 `board.db`는 바뀌지 않는다.

문서 링크와 함수 카탈로그도 같이 검사한다.

```bash
.venv/bin/python scripts/check_docs.py
```

## 폴더 구조

```text
ai-board-helper/
├── app.py                 Flask 앱, 라우트
├── repo.py                모든 SQL (DB 교체 지점)
├── schema.sql             posts · comments · chunks
├── config.py              .env 로딩
├── tags.py                태그 정규화
├── autotag.py             AI 태그 생성·저장
├── llm.py                 chat() / embed() 단일 통로
├── rag/
│   ├── document.py        글/댓글 → RAG 문서 텍스트
│   ├── chunker.py         문단·문장 경계 청킹 (운영)
│   ├── chunkers.py        실험용 fixed/semantic/hierarchical
│   ├── text.py            코드 펜스 제거
│   ├── indexer.py         submit() / index_post() / index_all()
│   ├── retriever.py       Dense 단일 순위
│   ├── grade.py           direct/case 분류
│   ├── answer.py          프롬프트 + 판정 + related/cases
│   ├── summary.py         제목 명시 글 요약 (scope)
│   ├── packaging.py       청크 선택(window/MMR/single)
│   ├── answer_eval.py     답변 eval 결정적 검사
│   ├── duplicate_eval.py  duplicate 점수 분포·sweep
│   ├── eval.py            임계값 스윕
│   └── index.py           재인덱싱 CLI
├── agent/
│   ├── context.py         tool별 trim + global context 예산
│   ├── evidence.py        tool 결과 → sources/related/max_score
│   ├── ledger.py          run-level CallLedger (반복/재시도)
│   ├── loop.py            Agent loop (selector/executor/workflow)
│   ├── router.py          intent → workflow/agent route
│   ├── runlog.py          run JSONL + 최근 100개 + step recorder
│   ├── selector.py        native function calling selector
│   ├── types.py           RouteDecision/ToolCall/Selection
│   └── workflows.py       writing_check 고정 workflow
├── tools/
│   ├── definitions.py     tool 스키마·handler 연결
│   ├── registry.py        검증·실행·호출 로그
│   ├── mcp.py             MCP JSON-RPC adapter
│   ├── audit.py           로그 redaction·rotation
│   ├── handlers.py        tool 구현
│   └── errors.py          구조화된 ToolError
├── eval/
│   ├── questions.json     검색 평가 60개 (tune 30 + heldout 30)
│   ├── answer_questions.json  답변 평가 13개
│   ├── agent_questions.json   Agent eval 5개
│   ├── chunking_questions.json 청킹 구간 평가 20개
│   ├── tag_questions.json     태그 품질 평가 10개
│   └── duplicate_pairs.json   duplicate 평가 60쌍
├── scripts/eval_retrieval.py  검색 평가 CLI
├── scripts/eval_answer.py     답변 평가 CLI
├── scripts/eval_agent.py      Agent tool 선택·근거 eval CLI
├── scripts/eval_chunking.py   청킹 전략 비교 실험 CLI
├── scripts/eval_tag.py        태그 품질 평가 CLI
├── scripts/eval_duplicate.py  duplicate 평가 CLI
├── scripts/check_docs.py      문서 링크·함수 카탈로그 검사
├── scripts/backfill_ai_tags.py  AI 태그 재생성
├── seed/
│   ├── generate.py        LLM으로 seed 생성
│   ├── load.py            날짜 shift + DB 적재
│   └── posts.json         seed 57개 (3,000자 이상 긴 글 5개 포함)
├── static/                목록·상세·작성·도우미 (common.js 공용)
├── tests/                 386개
└── docs/                  설계 · 함수 흐름 · 아키텍처 · ADR · 검증 · 백로그
```

## API

| Method | Path | 설명 | 상태 |
|---|---|---|---|
| GET | `/api/posts` | 목록 (태그 필터) | ✅ |
| GET | `/api/posts/<id>` | 상세 (댓글 포함) | ✅ |
| POST | `/api/posts` | 작성 + 자동 인덱싱 | ✅ |
| POST | `/api/posts/<id>/comments` | 댓글 + 재인덱싱 | ✅ |
| POST | `/api/rag/ask` | 근거 기반 답변 | ✅ |
| GET | `/api/tools` | tool 목록·inputSchema | ✅ |
| POST | `/api/tools/<name>` | tool 실행 | ✅ |
| GET | `/api/tools/logs` | 최근 호출 로그 (`trace_id` 필터) | ✅ |
| POST | `/mcp` | MCP JSON-RPC (`tools/list`·`tools/call`) | ✅ |
| POST | `/api/agent/run` | Agent 실행 (`writing_check`·`post_summary`·auto) | ✅ |
| GET | `/api/agent/runs` | 최근 Agent run 로그 (`limit`, `trace_id`) | ✅ |

AI 도우미의 자유 질문은 **Agent `auto`** 를 사용합니다. `/api/rag/ask`는 RAG 단독 호출과 eval용으로 남아 있습니다.

`/api/rag/ask` 응답:

```json
{
  "answer": "게시판에서 시간 동기화는 NTP/UTC로 해결한다고 합니다. ...",
  "mode": "answer",
  "sources": [{"post_id": "...", "title": "프로젝트 회고", "score": 0.729, "source_type": "comment", "snippet": "..."}],
  "related": [{"post_id": "...", "title": "프로젝트 회고", "score": 0.729, "source_type": "comment", "snippet": "..."}],
  "cases": [{"post_id": "...", "title": "모바일 앱 배포 ...", "score": 0.569, "source_type": "post", "snippet": "..."}],
  "max_score": 0.729
}
```

- `mode`: `answer`(직접 답) / `partial`(관련만) / `insufficient`(근거 없음)
- `sources`: 모델이 실제로 사용한 direct 근거
- `related`: 검색 상위 글 (답을 못 해도 표시)
- 화면은 `sources`를 **답변 근거**, `sources`를 뺀 `related`를 **참고 게시글**로 나눠 보여준다
- `cases`: direct가 아닌 관련 사례

### 오류 응답

| 코드 | 의미 |
|---|---|
| 400 | 입력 검증 실패 (`INVALID_ARGUMENTS`) |
| 404 | 없는 글 / 알 수 없는 tool (`POST_NOT_FOUND`, `UNKNOWN_TOOL`) |
| 500 | 예상 못한 tool 실행 오류 (`TOOL_FAILED`) |
| 502 | LLM 연결 오류 (`LLM_FAILED`), LLM 응답 형식 오류 (`LLM_BAD_OUTPUT`), agent 실행 실패 (`AGENT_FAILED`) |
| 501 | 아직 구현되지 않은 workflow/route |

## 데이터

- `posts`: 제목·본문·작성자·태그(JSON)·작성일
- `comments`: 글 ID·작성자·본문·작성일
- `chunks`: 글 ID·순서·텍스트·임베딩(JSON)·모델·`source_type`(post/comment)·`comment_id`
- `post_ai_tags`: 글 ID·AI 태그·모델·생성일 (표시하지 않고 검색에만 사용)

seed 57개는 **LLM 생성 + 수동 보강 후 검수**했고(긴 다주제 글 5개 포함), load 시 **가장 최근 글이 오늘이 되도록 날짜를 shift**한다. 그래서 "이번 주" 필터가 데모 때마다 살아 있다.

## RAG 구현

**인덱싱 (완료)**

1. 글 → `[제목][태그][본문]`, 댓글 → `[글: 제목][댓글 작성자] 내용`
2. 문단·문장 경계로 target 500 / max 700자 청킹, 마지막 문장 1개 overlap
3. `bge-m3`로 임베딩, L2 정규화
   - 사전학습 모델이라 게시글로 추가 학습하지 않음. 글은 벡터로 변환만 함
4. `chunks`에 저장, 글/댓글 작성 시 자동 재인덱싱

**질의 (완료)**

1. **제목 명시 글 요약**: 질문에 글 제목 + 요약 의도가 있으면 요청 범위(본문/댓글/전체)를 요약
2. 질문 임베딩 → 코사인으로 **Dense 순위**
3. 글 단위 대표 청크 top-3 (dense 최고 점수)
4. **Dense 최고 점수** < `MIN_SIMILARITY`(0.55) → LLM 없이 근거 부족 (`related`는 유지)
5. `RAG_GRADE`가 켜져 있으면 **direct/case 분류** (계획 표현은 case로 강등)
6. **direct만** 대상으로 **청크 패키징**
   - 기본 `RAG_PACKAGING=mmr`: 후보 10청크에서 MMR로 3청크
   - `single`: 글당 1청크, `adaptive`: window 실험
7. 패키징된 글+청크를 `[참고 N]` 아래에 묶어 답변 생성 → `{"status", "used_refs", "answer"}`
8. `none`/`used_refs` 없음 → `insufficient`, `related`/`cases` 유지
9. `partial`은 "게시판에는 직접 답이 없습니다" + 관련 내용, `answer`는 직접 답
10. 1인칭 계획은 프롬프트 규칙으로 "~라고 합니다"에 귀속

## Tool 구현

`tools/definitions.py`가 tool 스키마를, `tools/registry.py`가 검증·실행·로그를 맡는다. Agent는 registry를 직접 호출한다. `tools/mcp.py`는 core를 바꾸지 않고 MCP 경계만 제공한다.

| Tool | 입력 | 출력 |
|---|---|---|
| `search_posts` | `query`(선택), `keyword`, `tag`, `days`, `include_ai_tags`, `limit` | `mode`, 결과 (post_id, title, score, comment_count, snippet, created_at, tags) |
| `compose_draft` | `topic`, `title`(힌트), `body`(힌트) | `title`, `body`, `tags` (저장 안 함) |
| `get_post` | `post_id` | 글 + 댓글 (full) |
| `detect_duplicate` | `title`, `body`, `limit` | `level`, `is_duplicate`, `max_score`, 후보 |
| `suggest_title` | `body`, `title`, `limit` | 제목 후보 |
| `suggest_tags` | `title`, `body`, `limit` | `tags`, `source`(llm/fallback) |
| `weekly_report` | `days` | 최근 N일 글·댓글 수, top tags |
| `summarize_thread` | `post_id`, `scope` | 본문/댓글/전체 요약 |

- 검증: 필수·타입·길이·범위·알 수 없는 인자 (custom validator, [ADR-0018](docs/adr/0018-custom-tool-validation.md))
- 미지 인자 오류에는 `allowed` 키 목록을 넣어 Agent가 다음 호출에서 고칠 수 있게 한다 ([ADR-0027](docs/adr/0027-strict-validation-allowed.md))
- 에러: `UNKNOWN_TOOL`, `INVALID_ARGUMENTS`, `POST_NOT_FOUND`, `LLM_BAD_OUTPUT`, `LLM_FAILED`, `TOOL_FAILED`
- LLM 제공자 오류는 `LLM_FAILED`(502), tool 로직의 예상 못한 예외는 `TOOL_FAILED`(500)로 구분한다 ([ADR-0040](docs/adr/0040-llm-failed.md)).
- 로그: 최근 100건 + JSONL(redaction/rotation), `GET /api/tools/logs?trace_id=...`
- `search_posts`는 두 모드다. `query`가 있으면 Dense 의미 검색, 없으면 `tag`·`days`·`keyword` 중 최소 하나로 최신순 조회 (`score=null`).
- `get_post`는 full을 반환하고, Agent context 제한은 `agent/context.py`가 LLM messages에 넣기 전에 적용한다 ([ADR-0022](docs/adr/0022-agent-context-limit.md)).
- `detect_duplicate`는 `duplicate`(>=0.75)·`similar`(0.70~0.75)·`none`(<0.70) 3단계다. `candidates`는 항상 반환하고, duplicate/similar일 때 보여준다 ([ADR-0023](docs/adr/0023-duplicate-levels.md), [ADR-0042](docs/adr/0042-duplicate-threshold-075.md)).
- `suggest_tags`는 LLM 우선, 실패/빈 결과면 기존 태그 빈도 fallback. `source`로 구분한다 ([ADR-0024](docs/adr/0024-suggest-tags-fallback.md)).
- `compose_draft`는 `search_posts` → top 글 `get_post` → LLM 초안 → `suggest_tags`로 `{title, body, tags}`만 반환한다. 저장·발행하지 않는다 ([ADR-0039](docs/adr/0039-compose-draft-tool.md)).
- 태그 정규화는 `normalize_tags`(trim·#·공백·소문자·중복·5개) 후 `TAG_ALIASES` 매핑을 적용한다. 기존 글 태그는 마이그레이션하지 않고 검색 필터만 alias 그룹으로 매칭한다 ([ADR-0041](docs/adr/0041-tag-alias-map.md), [후보 문서](docs/tag-alias-candidates.md)).
- `search_posts`와 `detect_duplicate`는 분리 유지. 설명에 서로의 용도가 아님을 명시한다.
- 게시글 상세의 **AI 요약** 버튼은 `summarize_thread(post_id, scope="all")`을 호출한다.

```bash
curl http://localhost:5001/api/tools
curl -X POST http://localhost:5001/api/tools/search_posts \
  -H 'Content-Type: application/json' \
  -d '{"arguments": {"query": "문맥 교환", "limit": 3}}'

# query 없이 조건 조회 (최신순, score=null)
curl -X POST http://localhost:5001/api/tools/search_posts \
  -H 'Content-Type: application/json' \
  -d '{"arguments": {"days": 1}}'
```

응답 봉투:

```json
{"ok": true, "tool": "search_posts", "result": {"mode": "search", "count": 3, "results": []}}
{"ok": false, "tool": "search_posts", "error": {"code": "INVALID_ARGUMENTS", "message": "query 또는 tag/days/keyword 중 하나가 필요합니다.", "details": {"reason": "empty"}}}
{"ok": false, "tool": "search_posts", "error": {"code": "INVALID_ARGUMENTS", "message": "알 수 없는 인자입니다: top_k", "details": {"field": "top_k", "reason": "unknown", "allowed": ["days", "include_ai_tags", "keyword", "limit", "query", "tag"]}}}
```

### MCP adapter

`POST /mcp`는 JSON-RPC 2.0으로 `initialize`, `tools/list`, `tools/call`을 받는다. core `registry.run()`은 `{ok, tool, result|error}`를 그대로 유지하고, adapter가 MCP `CallToolResult`로 변환한다.

```json
{
  "content": [{"type": "text", "text": "{\"ok\": true, ...}"}],
  "structuredContent": {"ok": true, "tool": "search_posts", "result": {...}},
  "isError": false
}
```

- `structuredContent`에 core의 구조화 에러 코드를 보존한다.
- 알 수 없는 tool·인자는 JSON-RPC `-32602`, 알 수 없는 메서드는 `-32601`.
- 현재 transport는 HTTP JSON-RPC다. Streamable HTTP/SSE·stdio·세션·인증은 범위 밖 ([ADR-0019](docs/adr/0019-mcp-adapter.md)).
- 제품 데모는 Agent가 `registry.run()`을 직접 호출하고, MCP 데모는 `/mcp`에 테스트 클라이언트/curl로 확인한다. 외부 실제 클라이언트 연결은 선택이다.
- transport는 **교체 가능한 경계**다. stdio/Streamable HTTP로 바꿔도 `registry`·`handlers`·tool 스키마는 그대로다.

```bash
curl -X POST http://localhost:5001/mcp \
  -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

### 호출 로그

- 메모리 `deque(100)` + stdout: 즉시 조회·실시간
- `logs/tool_calls.jsonl`: 재시작 후에도 남는 JSONL
- `trace_id`/`step`: Agent 한 실행의 여러 tool 호출을 묶음
- arguments redaction: `post_id`·`scope`·`days`·`limit`·`tag`만 값 유지. `title`·`body`·`query`는 `_len`·`_hash`만
- 결과는 `result_keys`·`result_count`만
- rotation: `LOG_MAX_BYTES`(기본 5MB) × `LOG_BACKUP_COUNT`(기본 3)
- `LOG_PATH=""`이면 파일 로그 끔. `LOG_VERBOSE=1`은 로컬 preview

```json
{"at":"2026-12-14T01:30:00+00:00","trace_id":"run-1","step":1,"tool":"get_post","arguments":{"post_id":"p1"},"ok":true,"error":null,"duration_ms":1.2,"result_keys":["post"]}
```

### Agent run 로그

- `logs/agent_runs.jsonl`: run 1개당 1줄, tool step 배열 포함
- 메모리 `deque(100)`: `GET /api/agent/runs?limit=20&trace_id=...`로 즉시 조회
- 원문 대신 route/status/steps/tools/duration/context/redacted args만 기록
- rotation: `AGENT_LOG_MAX_BYTES`(기본 5MB) × `AGENT_LOG_BACKUP_COUNT`(기본 3)
- `AGENT_LOG_PATH=""`이면 파일 로그를 끄고 메모리만 사용

## Agent 구현 (Day 5)

```bash
curl -X POST http://localhost:5001/api/agent/run \
  -H 'Content-Type: application/json' \
  -d '{"intent":"auto","question":"게시판에서 RAG 관련 글 찾아줘"}'
```

- AI 도우미 **"질문"(자유 채팅)** → `/api/agent/run` `intent=auto`. Agent가 tool을 골라 답하고 근거를 반환
  - 답변 아래에 `사용한 tool` / `실패한 tool` 표시
  - 검색 결과·요약 후보·중복 후보에 `comment_count`를 표시 (`댓글 N`)
- `intent=writing_check` + `draft`: `detect_duplicate` → `suggest_title` → `suggest_tags` 고정 workflow
- `intent=post_summary` + `question`: 후보 검색 → `needs_choice` → 선택한 `post_id` 요약. AI 도우미의 "글 요약" 버튼이 사용
- `intent=auto`: native function calling으로 tool 선택. `MAX_STEPS=8`, route별 `max_steps`
- 일반 답변 근거: tool 결과를 `sources`/`related`/`max_score`로 채우고, 근거가 없으면 LLM 답변을 버리고 `insufficient` 반환
- 검색 결과: top1보다 `AGENT_SEARCH_MARGIN`(기본 0.15) 이상 낮은 결과는 제외. `snippet`은 미리보기이며, 요약은 `summarize_thread` 결과만 사용
- write 화면 "AI 초안 채우기": `POST /api/tools/compose_draft`로 제목·본문·태그를 입력칸에 채우고 저장은 기존 `POST /api/posts`가 담당
- write 화면 "AI로 점검": 중복 후보·제목·태그를 한 번에 표시하고, 저장은 기존 `POST /api/posts`가 담당
- 반복: run-level `CallLedger`가 `(tool, canonical args)`를 비교. 성공 반복은 skip/finalize, 오류는 1회 재시도
- context: tool 결과 8000자 + messages 전체 24000자. 초과 시 오래된 tool 결과를 `post_ids`/`summary` stub으로 교체
- 로그: tool 로그와 run 로그가 `trace_id`/`step`으로 연결
- 모델: `model="default"`는 `config.LLM_MODEL`로 해석

## AI 태그 (Day 4 보강)

작성자가 태그를 깜빡해도 검색되도록, AI가 뽑은 태그를 **표시 태그와 분리**해 저장한다.

```text
posts.tags        ← 작성자가 쓴 태그. 화면에 표시
post_ai_tags      ← AI 파생 태그. 화면에 표시하지 않고 검색에만 사용
```

- 글 저장 후 `AUTO_TAG=1`이면 `suggest_tags` tool로 AI 태그 생성 (LLM 실패 시 fallback 자동 재사용)
- `POST /api/posts`는 AI 태그 실패와 무관하게 201 유지
- 기존 글은 `.venv/bin/python scripts/backfill_ai_tags.py`로 재생성
- `search_posts(tag=..., include_ai_tags=true)`로 AI 태그 필터 사용
- 기본 태그 필터는 작성자 태그만 본다

## 평가

검색 품질을 `eval/questions.json` 60문항으로 측정한다. **tune 30 + held-out 30**로 나눠 임계값 과대적합을 줄였다.

```bash
.venv/bin/python scripts/eval_retrieval.py
```

| 항목 | 결과 |
|---|---|
| tune answerable 18 | hit@1 **15**, hit@3 18, 최저 0.624 |
| held-out answerable 25 | hit@1 **24**, hit@3 25, 최저 0.569 |
| tune related 2 | hit@3 2 |
| held-out related 0 | - |
| tune unrelated 10 | 최고 0.546 |
| held-out unrelated 5 | 최고 0.486 |
| threshold 0.55 | tune/held-out 모두 false refusal 0, false answer 0 |
| 오탐(avoid) | tune 1, held-out 0 |

긴 글·새 주제 질문을 추가한 뒤에도 answerable hit@3는 tune 18/18, held-out 25/25로 유지됐다. `MIN_SIMILARITY=0.55`는 held-out에서도 false refusal 0, false answer 0이라 유지한다. dense-only 비교는 **초기 23문항**에서 했다 ([ADR-0012](docs/adr/0012-dense-only-ranking.md)).

### 답변 평가

```bash
.venv/bin/python scripts/eval_answer.py
```

`eval/answer_questions.json` 13문항으로 확인한다.

- `sources`가 기대 글인가
- 무관 질문에 거절했는가
- 금지 문구가 없는가
- `must_include` 키포인트가 답변에 있는가
- 선택된 청크(최대 3개)에 키포인트가 있는가(context recall)

실행 결과 (기본 `mmr`, 3청크, 13문항, 최종 1회):

```text
cases: 13
source fail: 0 | refusal fail: 0 | must_not fail: 0
키포인트 누락(수동 리뷰): 3건
  - 문맥 교환이 뭐야? (2/3)
  - 문맥 교환과 스케줄링을 한 번에 정리해줘 (2/4)
  - RAG 청킹과 검색 평가를 한 번에 정리해줘 (0/4)
평균 청크: 2.0 | 평균 프롬프트: 718자
평균 응답 시간: 7.8s
```

8B 출력은 비결정적이라 **한 번의 통과가 보장은 아니다.** `must_include` 누락은 스크립트가 `리뷰`로 표시하고, 최종 판단은 사람이 한다.

### 청킹 전략 실험

```bash
.venv/bin/python scripts/eval_chunking.py
```

긴 다주제 글 3개를 추가한 57개 seed로 `fixed` / `sentence`(현재) / `semantic` 0.50·0.60 / `hierarchical`을 비교한다. 같은 seed, `bge-m3`, 검색·패키징을 고정하고 당시 검색 42문항 + 긴 글 구간 20문항을 측정한다.

| 전략 | 청크 | 문장 끝 | 인덱싱 | 긴 글 chunk@3 | 긴 글 context@3 |
|---|---:|---:|---:|---:|---:|
| fixed 500/100 | 198 | 68% | 9.4s | 19/20 | 19/20 |
| sentence 500/700/1 (현재) | 195 | 100% | 8.9s | **20/20** | **20/20** |
| semantic 0.50 | 164 | 100% | 24.2s | 18/20 | 18/20 |
| semantic 0.60 | 213 | 100% | 25.0s | 17/20 | 17/20 |
| hierarchical parent1500/child300 | 289 | 100% | 10.8s | **20/20** | **20/20** |

현재 문장 경계 청킹을 유지한다. Hierarchical은 긴 글 chunk@1이 18/20으로 가장 좋았지만 청크 수와 인덱싱 비용이 늘고 chunk@3/context@3 이득이 없었다. ([ADR-0038](docs/adr/0038-chunking-strategy-experiment.md))

### Agent eval

```bash
.venv/bin/python scripts/eval_agent.py
```

`eval/agent_questions.json` 5문항으로 확인한다.

- 목록/도메인 질문: `search_posts`를 호출하고 `sources`가 있는가
- 무관 질문: tool 없이 `insufficient`로 거절하는가
- 제목 없는 요약: `needs_choice` 후보를 반환하는가

모델 비결정성 때문에 1회 통과가 보장은 아니다. 실패하면 `trace_id`와 `tools_used`/`status`로 tool 선택 문제인지 답변 문제인지 분리한다.

실패는 `tool_selection`, `status_mismatch`, `missing_sources`, `missing_evidence`, `exception` 유형으로 집계한다.

### 태그 품질 eval

```bash
.venv/bin/python scripts/eval_tag.py
```

`eval/tag_questions.json` 10문항으로 `suggest_tags` 결과를 측정한다. 각 문항은 core `expected_tags`, 허용 `acceptable_tags`, 금지 `must_not`를 가진다.

| 지표 | 결과 |
|---|---|
| full coverage | 5/10 |
| avg coverage | 0.775 |
| avg precision | 0.520 |
| must_not 위반 | 0 |
| source | llm 10 / fallback 0 |

LLM이 `스레드풀`, `최적부분구조`, `networkdebugging`, `http2`, `hitk` 같은 한국어/변형 태그를 만들면 canonical 사전에 없어 precision이 떨어진다. alias 후보 문서에 추가할지 검토할 수 있다.

### Duplicate eval

`eval/duplicate_pairs.json` 60쌍(duplicate 20, similar 20, none 20)으로 점수 분포와 threshold를 측정한다.

```bash
.venv/bin/python scripts/eval_duplicate.py
```

| label | n | min | median | max |
|---|---|---|---|---|
| duplicate | 20 | 0.6925 | 0.8146 | 0.9159 |
| similar | 20 | 0.5674 | 0.7188 | 0.8153 |
| none | 20 | 0.3864 | 0.4407 | 0.5134 |

- `expected_post` hit@3: duplicate 20/20, similar 18/20
- threshold 0.78: precision 0.933, recall 0.700, F1 0.800, similar FP 1, none FP 0
- threshold 0.80: precision 0.923, recall 0.600, F1 0.727, similar FP 1, none FP 0
- threshold 0.75: precision 0.895, recall 0.850, F1 0.872, similar FP 2, none FP 0
- threshold 0.82: precision 1.000, recall 0.450, F1 0.621, similar FP 0, none FP 0

60쌍 확장 후 새 긴 글의 구간을 패러프레이즈한 duplicate 쌍들이 0.69~0.77로 낮게 나와 0.80 recall이 0.600으로 떨어졌다. 후보 top에는 모두 올랐지만, 긴 다주제 글에서는 전체 글 유사도가 희석되는 경향이 있다. 재검토 결과 **duplicate 0.75 / similar 0.70**으로 조정했다: recall 0.850, F1 0.872, similar FP 2, none FP 0 ([ADR-0042](docs/adr/0042-duplicate-threshold-075.md)).

### 청크 패키징 A/B

`single` / `adaptive` / `mmr`을 기존 11문항으로 비교했다.

| 항목 | single | adaptive | mmr (기본) |
|---|---|---|---|
| source/refusal/must_not fail | 0 | 0 | 0 |
| 키포인트 누락(1회) | 2건 | 1건 | 1건 (2회 모두) |
| 평균 청크 | 1.3 | 1.5 | 1.8 |
| 평균 프롬프트 | 585자 | 636자 | 591자 |
| 평균 응답 시간(1회) | 16.1s | 37.1s | 8.1~8.5s |

다중 청크 질문("문맥 교환 정의·비용·측정")은 single/adaptive **2/3**, MMR **3/3 (2회 모두)**였습니다. 남은 누락은 실행마다 다른 질문에서 발생한 8B 비결정성입니다. 그래서 **기본은 MMR**로 두고 single/adaptive는 비교·롤백용으로 유지합니다 ([ADR-0017](docs/adr/0017-mmr-default.md)).

### 긴 글(11청크) 검증

11청크짜리 긴 글 2개를 추가하고, MMR 선택 청크 수를 3과 5로 비교했다.

| 항목 | MMR 3청크 (기본) | MMR 5청크 |
|---|---|---|
| context recall (문맥 교환 / RAG) | 3/4, 2/4 | **4/4, 3/4** |
| 답변 키포인트 (문맥 교환 / RAG) | **2/4, 0~1/4** | 1/4, 0/4 |
| 평균 청크 | 2.0 | 2.9 |
| 평균 프롬프트 | 718자 | 980자 |
| 평균 응답 시간 | 9.2s | 9.8s |

5청크는 **context recall을 올렸지만 답변 커버리지는 오히려 떨어졌다.** 8B가 긴 context에서 핵심을 놓치는 쪽이 병목이라는 뜻이다. 그래서 `RAG_MMR_CHUNKS=3`을 유지한다. 긴 글 누락은 검색·MMR이 아니라 **생성 프롬프트/모델** 문제이므로, 다음 개선은 청크를 더 넣는 것이 아니라 "주어진 근거의 핵심을 모두 포함하라"는 프롬프트나 더 강한 모델이다.

## 문서

읽는 순서: **설계 → ADR → 배운 점**

| 문서 | 역할 |
|---|---|
| [설계](docs/design.md) | 현재 기준 요약 (범위·구조·API·계획) |
| [함수 흐름](docs/function_flow.md) | 요청·배치별 호출 순서와 함수 카탈로그 |
| [아키텍처](docs/architecture.md) | Mermaid 다이어그램 |
| [ADR](docs/adr/) | 결정의 정본 42개 (대체 포함, 대안·트레이드오프) |
| [용어집](GLOSSARY.md) | 같은 것을 같은 단어로 |
| [검증 기록](docs/verification.md) | 날짜별 테스트·수치 |
| [태그 alias 후보](docs/tag-alias-candidates.md) | 사람이 검토할 태그 alias 후보 로그 |
| [Day 5 설계 메모](docs/plans/day5-agent-design.md) | Agent 설계 결정과 남은 작업 |
| [백로그](docs/backlog.md) | 조건이 되면 할 일과 비범위 |

## 검증 요약

- 테스트 **386개** 통과
- Tool 8개: 스키마 검증·구조화 에러·호출 로그·schema contract 테스트
- Agent: native function calling selector, intent 기반 `RequestRouter`, `writing_check`·`post_summary` workflow, 공통 envelope
- Agent 안전장치: run-level `CallLedger`(성공 반복 skip, 오류 1회 재시도), tool별 8000자 + global 24000자 context 예산
- Agent 근거: tool 결과 → `sources`/`related`/`max_score`, 근거 없음 → `insufficient` 고정 문구
- Agent run 로그: `logs/agent_runs.jsonl` + 메모리 100개, `GET /api/agent/runs`, 원문 없이 step 요약
- 제목 없는 글 요약: 후보 `needs_choice` → AI 도우미 후보 버튼 → 선택 `post_id`로 요약
- Agent eval 5/5: listing/도메인 질문은 `search_posts` + sources, 주간 활동은 `weekly_report`, 무관 질문은 `insufficient`, 요약은 `needs_choice`
- 청킹 실험: 긴 글 20문항에서 현재 문장 청킹 20/20, hierarchical 20/20(청크 48%↑), semantic 17~18/20(2.7배 느림), fixed 19/20(문장 절단 32%)
- write AI 점검: 중복 후보·제목 후보·태그 후보 렌더, 후보 클릭 반영, 점검/저장 중복 요청 차단
- write AI 초안: `compose_draft`가 `search_posts`→`get_post`→LLM→`suggest_tags`로 `{title, body, tags}`만 반환, 저장 없음
- AI 도우미 답변: `tools_used`/`tools_failed`를 답변 아래 meta line으로 표시
- 후보 `comment_count`: `search_posts` query/browse·`detect_duplicate`·`post_summary` 후보·Evidence sources·AI 도우미/글쓰기 후보 UI에 댓글 수 표시
- 태그 alias: `TAG_ALIASES` 수동 사전 + 후보 문서. `tag=임베딩`이 `embedding`/`embeddings` 글 8개를 찾고, alias 인식 필터가 기존 저장 태그도 매칭
- LLM 오류 분리: provider 오류를 `llm.LLMError`로 감싸 tool/Agent에서 `LLM_FAILED` 502로 반환, 일반 tool 예외는 `TOOL_FAILED` 500 유지
- eval 확장: 검색 60문항(30/30) hit@3 43/43·threshold 0.55 오류 0, duplicate 60쌍(20/20/20), 태그 품질 10문항(coverage 0.775·precision 0.520·must_not 0), Agent 실패 유형 분류
- duplicate threshold: 60쌍 재검토로 duplicate 0.80→0.75 조정 (recall 0.600→0.850, F1 0.727→0.872, similar FP 2, none FP 0)
- AI 태그 6개: 생성·저장·표시 분리·AI 태그 필터·실패 허용
- `search_posts`: `tag` 필터 (`#OS` → `os`), `days=7` 기간 필터, `include_ai_tags`
- `weekly_report`: 최근 7일 글·댓글 수 + 상위 태그
- `suggest_title`: 문맥 교환 글 → 제목 후보 2개
- `detect_duplicate`: "문맥 교환 성능..." → 0.8231, `level=duplicate`
- `suggest_tags`: RAG 글 → `rag, embedding, chunk, overlap, experiment`
- 제목 명시 요약: `scope=post/comments/all`로 본문·댓글·전체 요약, `sources`는 해당 글
- 요약 범위 밖 섹션 제거: 댓글 요약 요청에 `[글 요약]`이 섞여도 댓글만 반환
- 모듈 경계 테스트: `flask`→`app.py`, `sqlite3`→`repo.py`, `openai`→`llm.py`
- `scripts/check_docs.py`: 깨진 링크 0, 함수 카탈로그 193개 일치
- seed 57개 / 댓글 75개 / 청크 195개
- 도메인 질문: "문맥 교환 비용" → `mode=answer`, 출처 2개
- 관련 질문: "O(nlogn) 알고리즘 알려줘" → `mode=partial`, 출처 2개, related 3개
- 무관 질문: "비트코인 시세" → `mode=insufficient`, 출처 0개
- "시간 동기화": direct 댓글만 sources, 로그인 장애 계획은 cases로 분리
- 임계값 미달 질문도 `related` 표시: "O(nlogn)인 알고리즘 뭐가 있어?" → related 3개
- 검색 평가: tune hit@3 11/11, held-out hit@3 17/17, 0.55에서 오류 0
- 답변 평가 13문항: source/refusal/must_not fail 0, 긴 글 2건은 키포인트 2/4·0~1/4 (실행 변동)
- 청크 패키징 A/B: MMR이 다중 청크 질문을 3/3으로 올림. 프롬프트는 single과 비슷 → 기본 MMR
- hybrid vs dense-only: 초기 23문항에서 모든 지표 동일 → dense-only로 단순화

## 한계

- 로컬 8B 모델이라 본문이 짧게 생성됨 → 11청크 긴 글 2개는 수동 보강
- 평가 문항이 60개(tune 30 + held-out 30)로 늘었지만 여전히 과대적합 위험과 수동 라벨 편향이 있음
- 긴 글 2건은 context recall 3/4·2/4여도 답변 키포인트는 2/4·0~1/4. 5청크로 늘리면 더 나빠져 생성 프롬프트/모델 개선이 필요
- `RAG_MMR_CHUNKS=3`은 로컬 8B 기준. 운영 Gemini로 전환하면 13문항으로 3 vs 5를 다시 평가
- Dense 단일이라 키워드 exact match 이점은 없음. eval 50문항+에서 손실이 보이면 hybrid/리랭커 재검토 ([ADR-0012](docs/adr/0012-dense-only-ranking.md))
- **답변 eval은 결정적 검사 + 수동 리뷰**다. LLM judge 자동화는 아직 없음
- 2콜 grading은 분류 호출이 추가됨 (`RAG_GRADE=auto`로 로컬에서만 켬)
- top-3에 오탐이 1건 남음 (리랭커는 백로그)
- Agent 일반 `auto` 경로는 integration test와 live smoke까지 확인했다. 다만 실제 모델의 tool 선택·답변 품질은 비결정적이라 eval 스크립트로 반복 측정한다
- Agent eval은 5개 시나리오라 tool 선택 회귀를 충분히 덮지 못한다. 질문을 늘리고 실패 유형을 분류해야 한다
- Agent 검색 결과는 절대 `MIN_SIMILARITY`가 아니라 top1 대비 `AGENT_SEARCH_MARGIN`으로 자른다. 넓은 목록 질문은 낮은 점수도 유지될 수 있다
- 청킹 실험은 긴 글 구간 20문항과 단순 semantic centroid 구현 기준이다. LLM 답변 키포인트 eval과 다른 semantic splitter는 별도 검증이 필요하다
- Agent 일반 답변의 `sources`는 final LLM이 실제로 인용한 refs가 아니라 tool 결과 전체다. 인용 선택이 필요하면 finalize에 used_refs를 요구해야 한다
- Tool core는 in-process registry이고, MCP 경계는 HTTP JSON-RPC adapter다. Streamable HTTP/SSE·stdio·세션·인증은 아직 없다
- 조회 API는 메모리 최근 100건만 본다. JSONL 파일은 남지만 API가 파일을 읽지는 않는다. 다중 프로세스는 별도 writer가 필요
- `LOG_VERBOSE=1`은 원문 preview를 남기므로 로컬 디버깅에서만 사용
- `suggest_title`·`suggest_tags`는 LLM 출력 품질에 의존한다. `suggest_tags` fallback은 문자 그대로 등장하는 기존 태그만 잡고, `detect_duplicate`의 0.75/0.70은 60쌍 eval로 조정한 경고 기준이다. 긴 글 구간 패러프레이즈는 여전히 일부만 duplicate로 잡힌다
- 기존 글의 태그 표시는 canonical로 마이그레이션하지 않았다. 검색 필터만 alias 그룹으로 매칭하므로 화면에는 `embeddings`/`db` 같은 예전 표기가 남을 수 있다
- `/api/tools*`, `/mcp`, `/api/agent/run`, `/api/agent/runs`는 **localhost 전제**이며 인증이 없다. 외부 노출 시 reverse proxy 인증·HTTPS·`debug=False`가 필요하다 ([ADR-0026](docs/adr/0026-http-localhost-only.md))
- `search_posts.days`는 **글 작성일** 기준이며 최근 N일(24시간×N)이다. 달력상 “어제”와 댓글 작성일 기준 검색은 별도 기능
- `search_posts`의 query 없는 browse 모드는 최신순이고 `score=null`이다. `offset` 페이지네이션은 아직 없다
- `weekly_report`의 `days=7`은 **최근 7일**이지 월~일 달력 주가 아님
- 제목 명시 요약은 질문에 제목이 정확히(구두점 무시) 포함될 때만 동작. "이 글"만 있으면 generic RAG로 감
- adaptive 패키징은 3청크 window라 긴 글 전체 커버를 보장하지 않음. 기본은 MMR
- AI 태그 생성은 글 저장 시 LLM 호출 1회(로컬 8B 기준 1~2초) 추가. `AUTO_TAG=0`으로 끌 수 있음
- AI 태그는 틀릴 수 있음. 기본 태그 필터에는 쓰지 않고 `include_ai_tags=true`일 때만 검색에 포함
- 동시성: WAL + timeout으로 소규모 동시 요청은 확인. LLM 요청 큐/레이트리밋은 없음
- 대규모 동시 쓰기, 큐 기반 인덱싱은 범위 밖 ([ADR-0004](docs/adr/0004-sync-indexing-separate-transaction.md))
- 확장/보류 항목 전체는 [백로그](docs/backlog.md)

## 배운 점

Day 5 이후에 작성한다.
