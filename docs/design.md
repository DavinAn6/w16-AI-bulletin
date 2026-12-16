# 설계

현재 구현의 기준이 되는 요약 문서. 결정의 이유와 대안은 [ADR](adr/)에 있다.

## 1. 범위

- **목표**: 학습 게시판 + RAG + MCP Tool + Agent
- **제외**: 회원가입·로그인, 글 수정·삭제
- **결과물**: 앱, seed 57개, RAG/MCP/Agent 코드, 테스트 질문 5개, README

## 2. 확정 사항

| 항목 | 결정 | ADR |
|---|---|---|
| DB | SQLite + 파이썬 코사인 | [0001](adr/0001-sqlite-over-postgres.md) |
| 태그 | 자유 입력 + 저장 시 정규화 | [0002](adr/0002-tags-free-text-normalization.md) |
| 댓글 | 별도 청크 + 글 제목 prefix | [0003](adr/0003-comments-as-separate-chunks.md) |
| 인덱싱 | 동기 + 별도 트랜잭션 | [0004](adr/0004-sync-indexing-separate-transaction.md) |
| 모델 교체 | 전체 재인덱싱 | [0005](adr/0005-reindex-on-model-change.md) |
| seed 날짜 | 절대 날짜 + load 시 shift | [0006](adr/0006-seed-date-shift.md) |
| 청킹 | 문단·문장 경계 우선, 전략 실험 후 유지 | [0007](adr/0007-chunking-paragraph-sentence.md), [0038](adr/0038-chunking-strategy-experiment.md) |
| RAG 답변 | 글 단위 top-k + 3단계 근거 판정 | [0008](adr/0008-rag-answer-policy.md) |
| 검색 | Dense 단일 (코사인) | [0012](adr/0012-dense-only-ranking.md) |
| 답변 말투 | 1인칭 계획 귀속 | [0010](adr/0010-answer-voice-attribution.md) |
| 참고 역할 | direct/case 분류 후 direct만 답변 | [0011](adr/0011-direct-case-grading.md) |
| Tool | in-process registry + MCP adapter | [0013](adr/0013-mcp-tool-registry.md), [0019](adr/0019-mcp-adapter.md) |
| Tool 검증 | custom validator (JSON Schema 부분집합) | [0018](adr/0018-custom-tool-validation.md) |
| Tool 로그 | redacted JSONL + rotation | [0020](adr/0020-tool-call-log.md) |
| 검색 계약 | `search_posts` 의미 검색 + 조건 조회 | [0021](adr/0021-search-posts-modes.md) |
| 중복 판정 | duplicate/similar/none 3단계 (0.75/0.70) | [0023](adr/0023-duplicate-levels.md), [0042](adr/0042-duplicate-threshold-075.md) |
| 태그 제안 | LLM + 기존 태그 fallback | [0024](adr/0024-suggest-tags-fallback.md) |
| 태그 정규화 | normalize_tags + 수동 alias 사전 + alias 인식 필터 | [0025](adr/0025-tag-normalization-alias.md), [0041](adr/0041-tag-alias-map.md) |
| HTTP 노출 | localhost 전제, 인증 보류 | [0026](adr/0026-http-localhost-only.md) |
| 글 요약 | 제목 명시 시 본문/댓글/전체 | [0014](adr/0014-named-post-summary.md) |
| AI 태그 | 표시 태그와 분리한 파생 테이블 | [0015](adr/0015-ai-tags-derived.md) |
| 청크 선택 | MMR (λ=0.7, 후보 10) | [0017](adr/0017-mmr-default.md) |

- 개발 LLM: Ollama `qwen3:8b`
  - thinking 기본 off (`LLM_NO_THINK=1`). 이유: ① thinking이 `max_tokens`를 먼저 소모해 빈 응답이 났고, ② RAG 답변은 검색·인용이 핵심이라 thinking 이득이 작다.
  - 판단 작업(중복·논쟁)은 `chat(..., reasoning_effort="low")`로 호출별로 켤 수 있다.
- 임베딩: `bge-m3` (1024차원, L2 정규화)
- 프론트: 바닐라 HTML/CSS/JS
- 작업 순서: **테스트 케이스 먼저 → 구현**

## 3. 구조

```text
app.py                 Flask 라우트
repo.py                모든 SQL (DB 교체 지점)
schema.sql             posts · comments · chunks
config.py              .env 로딩
tags.py                태그 정규화
autotag.py             AI 태그 생성·저장
llm.py                 chat() / embed() 단일 통로
rag/document.py        글·댓글 → 문서 텍스트
rag/chunker.py         문단·문장 청킹 (운영)
rag/chunkers.py        실험용 fixed/semantic/hierarchical
rag/text.py            코드 펜스 제거
rag/indexer.py         submit() / index_post() / index_all()
rag/retriever.py       Dense 단일 순위
rag/grade.py           direct/case 분류
rag/answer.py          프롬프트 + 판정 + related/cases
rag/summary.py         제목 명시 글 요약 (scope)
rag/packaging.py       청크 선택(window/MMR/single)
rag/answer_eval.py     답변 eval 결정적 검사
rag/eval.py            임계값 스윕
rag/tag_eval.py        태그 품질 eval(coverage/precision/must_not)
rag/index.py           재인덱싱 CLI
agent/context.py       tool별 trim + global context 예산
agent/evidence.py      tool 결과 → sources/related/max_score
agent/ledger.py        run-level CallLedger
agent/loop.py          Agent loop (selector/executor/workflow)
agent/router.py        intent → workflow/agent route
agent/runlog.py        run JSONL + memory tail + step recorder
agent/selector.py      native function calling selector
agent/types.py         shared dataclasses
agent/workflows.py     writing_check workflow
tools/definitions.py   tool 스키마·handler 연결 (SEARCH/WRITING/REPORT)
tools/registry.py      tool 검증·실행·로그
tools/mcp.py           MCP JSON-RPC adapter
tools/audit.py         로그 redaction·rotation
tools/handlers.py      tool 구현
tools/errors.py        ToolError
eval/questions.json    검색 평가 60개 (tune 30 + heldout 30)
eval/answer_questions.json  답변 평가 13개
eval/agent_questions.json   Agent eval 5개
eval/chunking_questions.json 청킹 구간 평가 20개
eval/tag_questions.json    태그 품질 평가 10개
scripts/eval_retrieval.py 검색 평가 CLI
scripts/eval_answer.py    답변 평가 CLI
scripts/eval_agent.py     Agent tool 선택·근거 eval CLI
scripts/eval_chunking.py  청킹 전략 비교 실험 CLI
scripts/eval_tag.py       태그 품질 평가 CLI
scripts/check_docs.py     문서 링크·함수 카탈로그 검사
scripts/backfill_ai_tags.py  AI 태그 재생성
seed/generate.py       LLM으로 seed 생성
seed/load.py           날짜 shift + 적재
static/                목록·상세·작성·도우미 (common.js 공용)
tests/                 386개
docs/                  설계 · 함수 흐름 · 아키텍처 · ADR · 검증 · 백로그
```

전체 그림은 [아키텍처](architecture.md) 참고. 함수 단위 호출 순서는 [함수 흐름](function_flow.md)에 있다.

## 4. 데이터 모델

```sql
posts(id, title, body, author, tags, created_at)
comments(id, post_id, author, body, created_at)
chunks(id, post_id, chunk_index, text, embedding, model, created_at, source_type, comment_id)
post_ai_tags(post_id, tag, model, created_at)
```

- `tags`는 JSON 배열. 필터는 `json_each`.
- `post_ai_tags`는 AI가 글을 분석해 뽑은 **파생 태그**다. 화면에는 `posts.tags`만 보여준다.
- `embedding`은 JSON 문자열(1024개 실수).
- `source_type`은 `post` 또는 `comment`. 댓글 청크는 `comment_id`를 가진다.
- `chunks`·`post_ai_tags`는 파생 데이터다. 원본은 `posts`/`comments`이며 언제든 재생성한다.
- SQLite는 **WAL 모드**, `busy_timeout` 10초. 읽기와 쓰기가 서로를 덜 막는다. 쓰기는 여전히 직렬이다.

## 5. API

| Method | Path | 설명 | 상태 |
|---|---|---|---|
| GET | `/api/posts` | 목록 (태그 필터) | 완료 |
| GET | `/api/posts/<id>` | 상세 (댓글 포함) | 완료 |
| POST | `/api/posts` | 작성 + 자동 인덱싱 | 완료 |
| POST | `/api/posts/<id>/comments` | 댓글 + 재인덱싱 | 완료 |
| POST | `/api/rag/ask` | 근거 기반 답변 | 완료 |
| GET | `/api/tools` | tool 목록·스키마 | 완료 |
| POST | `/api/tools/<name>` | tool 실행 | 완료 |
| GET | `/api/tools/logs` | 최근 호출 로그 (`trace_id` 필터) | 완료 |
| POST | `/mcp` | MCP JSON-RPC (`tools/list`·`tools/call`) | 완료 |
| POST | `/api/agent/run` | Agent 실행 (`writing_check`·`post_summary`·auto) | 완료 |
| GET | `/api/agent/runs` | 최근 Agent run 로그 | 완료 |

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

오류: 400(입력), 404(없는 글·tool), 500(tool 실행), 502(LLM 연결·LLM 응답 형식·agent 실패), 501(미구현 workflow/route).

## 6. seed

- 57개 (LLM 30 + 수동 보강 4 + targeted 18 + long-post 5), 댓글 75개.
- 주제: RAG/AI, OS, 네트워크, 알고리즘, 회고, 협업/테스트, DB/도구.
- 특수 글: 거의 중복 2쌍(문맥 교환·DP), 논쟁 댓글, 2,064자 긴 글, 태그 없는 글 2개, 11청크 긴 글 2개(3,709자·3,828자).
- 생성 → 검수 → 적재. 날짜와 태그는 [ADR-0006](adr/0006-seed-date-shift.md), [ADR-0002](adr/0002-tags-free-text-normalization.md).

## 7. RAG

**인덱싱 (완료)**

1. 글 → `[제목][태그][본문]`, 댓글 → `[글: 제목][댓글 작성자] 내용`
2. 문단·문장 경계 청킹 (target 500 / max 700자, 마지막 문장 1개 overlap)
3. `bge-m3` 임베딩 + L2 정규화 (사전학습 모델, 게시글로 추가 학습하지 않음)
4. `chunks` 저장. 글/댓글 작성 시 자동 재인덱싱

**질의 (완료)**

1. **제목 명시 글 요약**: 질문에 글 제목 + 요약 의도가 있으면 요청 범위(본문/댓글/전체)를 요약 ([ADR-0014](adr/0014-named-post-summary.md))
2. 질문 임베딩 → 코사인으로 **Dense 순위**
3. 글 단위 대표 청크 top-k (dense 최고 점수)
4. 임계값은 **Dense 최고 점수** < `MIN_SIMILARITY`(0.55) → LLM 없이 근거 부족 (`related`는 유지)
5. `RAG_GRADE`가 켜져 있으면 **분류 콜**: direct/case (`검토 중` 등 계획 표현은 case로 강등)
6. **direct만** 대상으로 **청크 패키징**
   - 기본 `RAG_PACKAGING=mmr`: 후보 10청크에서 MMR로 3청크
   - `single`: 글당 대표 청크 1개, `adaptive`: window 실험
7. 패키징된 글+청크를 `[참고 N]` 아래에 묶어 답변 생성 → `{"status", "used_refs", "answer"}`
8. `none`/`used_refs` 없음 → `insufficient`, `related`/`cases` 유지
9. `partial`은 "게시판에는 직접 답이 없습니다" + 관련 내용, `answer`는 직접 답
10. 1인칭 계획은 프롬프트 규칙으로 "~라고 합니다"에 귀속 (후처리는 제거, [ADR-0010](adr/0010-answer-voice-attribution.md))

`RAG_GRADE=auto`는 로컬 LLM일 때 켜지고, 호스티드에서는 1콜과 eval로 비교한 뒤 끈다.

## 8. MCP Tool / Agent

### Tool (Day 4 완료)

- 8개: `search_posts`, `get_post`, `detect_duplicate`, `suggest_title`, `suggest_tags`, `weekly_report`, `summarize_thread`, `compose_draft`
- 정의: `name`, `description`, `inputSchema` (JSON Schema 부분집합)
- 검증: 필수·타입·문자열 길이·정수 범위·알 수 없는 인자. 미지 인자 오류에는 `allowed` 키 목록 ([ADR-0018](adr/0018-custom-tool-validation.md), [ADR-0027](adr/0027-strict-validation-allowed.md))
- 응답: `{ok:true, tool, result}` 또는 `{ok:false, tool, error:{code,message,details}}`
- 에러 코드: `UNKNOWN_TOOL`, `INVALID_ARGUMENTS`, `POST_NOT_FOUND`, `LLM_BAD_OUTPUT`, `LLM_FAILED`, `TOOL_FAILED` ([ADR-0040](adr/0040-llm-failed.md))
- 로그: deque(100) + stdout + redacted JSONL(`logs/tool_calls.jsonl`), `GET /api/tools/logs?trace_id=...`
- 로그 redaction: `post_id`·`scope`·`days`·`limit`·`tag`만 값, `title`·`body`·`query`는 길이·해시. 결과는 키·개수만
- MCP 경계: `tools/mcp.py`가 JSON-RPC `initialize`/`tools/list`/`tools/call`을 처리하고, core 응답을 `content`+`structuredContent`+`isError`로 변환 ([ADR-0019](adr/0019-mcp-adapter.md))
- MCP transport는 교체 가능한 경계다. 제품 데모는 Agent→registry, MCP 데모는 `/mcp` 테스트 클라이언트로 확인한다. 외부 실제 클라이언트 연결은 선택.
- `search_posts`: `query`가 있으면 Dense 의미 검색, 없으면 `tag`·`days`·`keyword` 중 최소 하나로 최신순 조회 (`score=null`)
- 후보 응답 공통: `comment_count` 포함. `search_posts` query/browse, `detect_duplicate` 후보, `post_summary` `needs_choice` 후보, Evidence sources에 전달하고 UI에 `댓글 N` 표시
- `search_posts` 검색 모드: `keyword`·`tag`·`days`가 있으면 검색 전에 해당 조건으로 청크를 제한. `include_ai_tags=true`면 AI 태그도 필터에 포함
- `get_post`: 본문+댓글 full. Agent context 제한은 `agent/context.py`가 LLM messages에 넣기 전에 적용 ([ADR-0022](adr/0022-agent-context-limit.md))
- `/api/tools*`, `/mcp`, `/api/agent/run`, `/api/agent/runs`는 localhost 전제이며 인증이 없다. 외부 노출 시 reverse proxy 인증·HTTPS·`debug=False`가 필요하다 ([ADR-0026](adr/0026-http-localhost-only.md))
- 테스트: 기본 pytest는 unit/API mock + tool schema contract, 실제 LLM은 eval 스크립트 ([ADR-0028](adr/0028-test-strategy-schema-contract.md))
- `search_posts`와 `detect_duplicate`는 분리 유지. 설명에 "중복 판정 아님/일반 검색 아님"을 명시해 Agent 선택을 돕는다.
- 게시글 상세의 AI 요약 버튼은 `summarize_thread(post_id, scope="all")`을 호출한다.
- `detect_duplicate`: `duplicate`(>=0.75)·`similar`(0.70~0.75)·`none`(<0.70) 3단계. `candidates`는 항상 반환 ([ADR-0023](adr/0023-duplicate-levels.md), [ADR-0042](adr/0042-duplicate-threshold-075.md))
- `suggest_title`: LLM이 JSON 제목 후보를 제안, 중복 제거
- `suggest_tags`: LLM이 JSON 태그를 제안 → `normalize_tags`로 정규화. 실패/빈 결과면 기존 태그 빈도 fallback, `source` 반환 ([ADR-0024](adr/0024-suggest-tags-fallback.md))
- `weekly_report`: 최근 N일 글·댓글 수와 상위 태그를 SQL로 집계
- `summarize_thread`: 글 ID로 본문/댓글/전체 요약 (`scope`)

### AI 태그 (Day 4 보강)

- 글 저장 후 `AUTO_TAG=1`이면 `autotag.generate()`가 `suggest_tags` tool로 AI 태그를 생성한다. fallback 로직도 그대로 재사용한다.
- `post_ai_tags`에 `(post_id, tag, model, created_at)`로 저장한다. 표시 태그는 건드리지 않는다.
- `GET /api/posts/<id>`에는 AI 태그를 노출하지 않는다.
- `search_posts(tag=..., include_ai_tags=true)`로 내부 검색에 사용할 수 있다.
- 기존 글은 `scripts/backfill_ai_tags.py`로 재생성한다.
- AI 태그 생성 실패는 글 저장을 막지 않는다.

### Agent (Day 5 완료)

- 검토용 설계 메모: [day5-agent-design.md](plans/day5-agent-design.md)
- 구현: `RequestRouter`(intent→workflow/agent), `AgentLoop`, `LlmToolSelector`, `writing_check`·`post_summary` workflow, `Evidence`, `CallLedger`, global context 예산, run 로그, `/api/agent/run`·`/api/agent/runs`
- UI 역할: AI 도우미 "질문"은 자유 채팅 `auto`, "글 요약"은 `post_summary`, 글쓰기 "AI로 점검"은 `writing_check`. `/api/rag/ask`는 RAG 단독 호출/eval용으로 유지
- AI 도우미 결과: 답변 아래에 `tools_used`(성공 tool)와 `tools_failed`(tool/코드)를 meta line으로 표시
- `writing_check`는 LLM loop 없이 고정 tool 3단계. 응답 `steps=3`은 LLM 호출이 아니라 tool 단계 수
- 요청 유형: UI/API intent + LLM tool 선택, classifier/router는 보류 ([ADR-0030](adr/0030-day5-request-intent.md))
- Tool 선택: native function calling + tool 8개, prefilter 없음 ([ADR-0031](adr/0031-day5-default-model-seam.md))
- 루프: step=LLM 호출, 전역 `MAX_STEPS=8` + `RouteDecision.max_steps`, step당 tool 최대 3개, 마지막 turn은 tool 없이 finalize ([ADR-0032](adr/0032-day5-loop-end.md))
- 반복: run-level `CallLedger` + 정규화 args + 상태 기반 skip/retry ([ADR-0033](adr/0033-day5-call-ledger.md))
  - 구현: `agent/ledger.py`, key `(tool, canonical_json(args))`. 성공 반복 skip/finalize, 오류 1회 재시도
- 로그: `logs/agent_runs.jsonl` + 메모리 tail, `trace_id`로 tool 로그와 연결 ([ADR-0034](adr/0034-day5-agent-log-context.md))
  - 구현: `agent/runlog.write()`가 run 1줄 + `steps_detail` 기록, `GET /api/agent/runs`로 최근 100개 조회
- context: tool별 8000자 + messages 전체 24000자, 초과 시 오래된 tool 결과 제거·truncated 표시
  - 구현: `agent/context.limit_tool_result()` + `apply_budget()`. global 초과 시 오래된 tool 결과를 post_ids/summary stub으로 교체
- 실패 답변: `answer`/`partial`/`insufficient`/`error` status, related만 있으면 partial ([ADR-0035](adr/0035-day5-failure-answer.md))
  - 구현: `agent/evidence.py`가 tool 결과를 `sources`/`related`/`max_score`로 정리. 근거가 없으면 LLM 답변을 버리고 `insufficient` 고정 문구
  - 검색 결과는 top1 대비 `AGENT_SEARCH_MARGIN`(0.15) 미만을 제외. `snippet`은 미리보기, 요약은 `summarize_thread` 결과만 사용
- write AI 초안: `compose_draft` tool(`topic` 필수, `title`/`body` 힌트)이 search→get→LLM→suggest_tags로 `{title, body, tags}`만 반환. UI는 `POST /api/tools/compose_draft` 직접 호출, 저장은 `POST /api/posts` ([ADR-0039](adr/0039-compose-draft-tool.md))
- write AI 점검: `/api/agent/run` + `intent=writing_check`, workflow가 duplicate/title/tags 실행 ([ADR-0036](adr/0036-day5-write-check.md))
  - 구현: `write.html` "AI로 점검" → API 1회, 중복 후보·제목·태그 버튼 렌더. 저장은 `POST /api/posts` 분리
- 제목 없는 글 요약: `intent=post_summary` → `search_posts` 후보 → `needs_choice` → 선택 `post_id` → `summarize_thread`
  - 구현: `workflows.run_post_summary`, AI 도우미 "글 요약" 버튼, 후보 버튼 클릭 시 `post_id` 재요청
- 응답: 공통 envelope + route별 `result`, `status`/`trace_id`/`tools_used`/`tools_failed` ([ADR-0037](adr/0037-day5-agent-response.md))
- 모델 라우팅: 현재 `default`/`None` policy, multi-model router/step policy seam 유지
  - 구현: `llm.chat`/`llm.chat_tools`가 `model="default"`를 `config.LLM_MODEL`로 해석한다
- 요청 유형 분류 → tool 선택 → 실행 → 결과 확인 → 반복
- tool 선택 유도: system prompt + tool description에 "주제+기간 목록은 search_posts, 전체 활동량은 weekly_report" 명시
- 안전장치: `MAX_STEPS`, 같은 (tool, args) 반복 감지, 실패 사유 최종 답변 반영, tool 목록 표시, 실행 로그
- 진행 순서: 설계 메모 확인 → TDD 구현 → 결정 시점 ADR ([ADR-0029](adr/0029-day5-design-first.md))

## 9. 계획과 현황

| Day | 내용 | 상태 |
|---|---|---|
| 1 | 게시판 CRUD + 화면 + seed | 완료 |
| 2 | LLM 통로 + 인덱싱 | 완료 |
| 3 | RAG 검색 + 답변 + 출처 | 완료 |
| 4 | MCP Tool | 완료 |
| 5 | Agent + 통합 시나리오 | 완료 |

## 10. 평가

- `eval/questions.json`: **tune 30 + held-out 30 = 60문항**
- `eval/duplicate_pairs.json`: duplicate/similar/none 각 20쌍 = 60쌍, `scripts/eval_duplicate.py`로 sweep
- `eval/agent_questions.json`: Agent 5문항. `scripts/eval_agent.py`가 tool 선택·sources·insufficient·needs_choice를 확인
- `eval/chunking_questions.json`: 긴 글 구간 20문항. `scripts/eval_chunking.py`가 fixed/sentence/semantic/hierarchical을 비교
  - 결과: 현재 문장 청킹 유지. 긴 글 chunk@3/context@3 20/20, hierarchical은 chunk@1만 높고 비용 증가, semantic은 느리고 recall 하락 ([ADR-0038](adr/0038-chunking-strategy-experiment.md))
- `eval/tag_questions.json`: 태그 품질 10문항. `scripts/eval_tag.py`가 core coverage, acceptable precision, must_not 위반, llm/fallback source를 집계
- `scripts/eval_retrieval.py`: hit@1/hit@3, threshold별 false refusal/answer, related retrieved, avoid(오탐)
- `scripts/check_docs.py`: 문서 링크 + `모듈.함수` 카탈로그 (경로 기준)
- 결과:
  - tune answerable 18: hit@1 15, hit@3 18, 최저 0.624
  - held-out answerable 25: hit@1 24, hit@3 25, 최저 0.569
  - unrelated 최고: tune 0.546, held-out 0.486
  - threshold 0.55: tune/held-out 모두 false refusal 0, false answer 0
- 60문항 확장 후에도 answerable hit@3는 43/43, threshold 0.55 false refusal/answer 0.
- duplicate 60쌍: duplicate 20/20·similar 18/20 expected hit@3, 0.75 recall 0.850·F1 0.872 (0.80은 recall 0.600).
- 태그 품질 10문항: full 5/10, avg coverage 0.775, avg precision 0.520, must_not 0, llm 10.
- **hybrid vs dense-only**: 초기 23문항에서 모든 지표가 동일 → dense-only 채택 ([ADR-0012](adr/0012-dense-only-ranking.md))
- "시간 동기화" 오탐은 top-3에 1건. 2콜 grading으로 답변에서 제외.
- **답변 eval은 결정적 검사 + 수동 리뷰**다. `eval/answer_questions.json` 13문항으로 source/refusal/must_not/키포인트를 확인한다. LLM judge 자동화는 아직 없다.
- **청크 패키징 A/B**: single/adaptive/MMR. MMR은 다중 청크 질문을 3/3으로 올렸고 프롬프트는 single과 비슷, adaptive보다 작다. 기본 MMR ([ADR-0017](adr/0017-mmr-default.md)).
- **긴 글(11청크) 검증**: MMR 3청크는 context recall 3/4·2/4, 답변 키포인트 2/4·0~1/4. 5청크는 context recall 4/4·3/4로 올랐지만 키포인트는 1/4·0/4로 악화됐다. 8B가 긴 context에서 핵심을 놓치는 생성 병목이라 `RAG_MMR_CHUNKS=3`을 유지한다. 이 결론은 로컬 8B 기준이며, 운영 Gemini 전환 시 3 vs 5를 재평가한다.
- **duplicate eval**: 60쌍에서 duplicate median 0.8146, similar median 0.7188, none max 0.5134. 재검토 후 0.75/0.70으로 조정(recall 0.850, F1 0.872) ([ADR-0042](adr/0042-duplicate-threshold-075.md)).
- **리랭커는 보류**: hit@3는 좋지만 top-3 정밀도에 오탐이 있다. 코퍼스가 커지거나 오탐이 늘면 도입한다.

확장·보류 항목과 트리거는 [백로그](backlog.md)에 정리한다.

## 11. 환경

| 항목 | 상태 |
|---|---|
| Ollama | 설치됨 (qwen3:8b, bge-m3) |
| OpenCode Go | 개발 작업용 |
| Gemini API | 무료 티어, 제출 시 전환 예정 |
| 결제 | 추가 결제 없이 진행 |
