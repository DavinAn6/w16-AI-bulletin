# Day 4–5 결정과 고민 정리

팀 공유용 요약. “무엇을 만들었나”보다 **왜 그렇게 결정했고, 무엇을 버렸고, 무엇이 아직 불확실한지**에 초점을 둔다. 결정의 정본은 각 ADR이고, 이 문서는 설명용이다.

## 3분 요약

- **Day 4**: 게시판 기능을 AI가 안전하게 호출할 수 있도록 tool 계약을 만들었다. 핵심은 7개 tool, 엄격한 입력 검증, 구조화 에러, MCP adapter, redacted JSONL 로그다. tool 결과는 full로 유지하고, LLM에 넣기 전에만 자른다.
- **Day 5**: 그 tool을 스스로 고르는 Agent loop를 붙였다. 별도 요약 classifier 없이 `intent`를 구조 신호로 쓰고, native function calling으로 tool을 고른다. 루프는 `MAX_STEPS`, run-level `CallLedger`, context 예산, run 로그로 제한한다.
- **안전 원칙**: 판단은 LLM이 하되, **후보 선택·반복 감지·context 제한·상태 코드**는 코드가 결정한다. 근거가 없으면 LLM 답변을 버리고 `insufficient`로 거절한다.
- **현재 상태**: 전체 테스트 345개, 문서 함수 카탈로그 174개, Agent eval 5/5. `writing_check`, `post_summary`, 자유 질문 Agent, write 화면 AI 점검이 동작한다.
- **남은 것**: 8B tool 선택의 비결정성, 응답 지연, `sources`가 실제 인용 refs가 아니라는 점, 자유 질문에 요약 후보 선택을 완전히 통합하는 일.

## Day 4 — Tool/MCP에서 내가 결정한 것

| 결정 | 선택 | 이유 | 버린 대안 / 보류 | ADR |
|---|---|---|---|---|
| Tool 입력 검증 | custom validator | 의존성 0, 한국어 `field/reason`, 7개 평면 인자에 충분 | jsonschema/Pydantic은 지금 규모에 과함. 중첩 스키마가 필요해지면 재검토 | [0018](adr/0018-custom-tool-validation.md) |
| 검증 엄격도 | strict + `allowed` 안내 | 잘못된 호출을 조용히 숨기지 않으면서 수정 정보를 줌 | unknown 무시, coerce/alias는 계약과 실제 동작을 갈라놓음 | [0027](adr/0027-strict-validation-allowed.md) |
| Tool 구조 | `definitions.py` + `registry.py` 분리 | 스키마/handler 연결과 검증·실행·로그의 경계를 나눔 | 한 파일에 몰아넣으면 테스트와 교체가 어려움 | [0018](adr/0018-custom-tool-validation.md) |
| MCP 경계 | JSON-RPC adapter | core `{ok,result\|error}`를 유지하면서 외부 MCP 클라이언트를 지원 | MCP SDK/stdio/SSE는 별도 프로세스·의존성·디버깅이 큼 | [0019](adr/0019-mcp-adapter.md) |
| Tool 로그 | redacted JSONL + memory deque + stdout | 재시작 후에도 남고, `trace_id`로 묶이며, 원문을 저장하지 않음 | 원문 JSONL은 본문·질문이 디스크에 남음. SQLite는 스키마 비용 | [0020](adr/0020-tool-call-log.md) |
| `search_posts` | 의미 검색 + 조건 조회 두 모드 | tool 수를 7개로 유지하고 과제의 `search_posts(tag=...)` 계약을 지킴 | `list_posts` 분리는 Agent 선택 부담과 과제 계약 불일치 | [0021](adr/0021-search-posts-modes.md) |
| `get_post` / context | tool은 full, harness가 trim | API/MCP/UI는 전체 데이터를 받고 LLM만 예산 안에서 봄 | tool에서 자르면 다른 소비자도 손실 | [0022](adr/0022-agent-context-limit.md) |
| 중복 판정 | `duplicate >= 0.80`, `similar >= 0.70`, `none` | warning과 duplicate를 구분하고, candidates는 항상 반환 | 단일 threshold는 오탐/누락이 한쪽으로 치우침. LLM judge는 비용·비결정성 | [0023](adr/0023-duplicate-levels.md) |
| `suggest_tags` | LLM + 기존 태그 fallback | 새 태그 생성과 결정적 안전망을 모두 얻음 | LLM only는 JSON 실패 시 빈 결과, deterministic only는 새 태그 불가 | [0024](adr/0024-suggest-tags-fallback.md) |
| AI 태그 저장 | `post_ai_tags` 분리 | 작성자 표시 태그를 건드리지 않고 검색에만 사용 | 표시 태그에 섞으면 사용자 의도가 바뀜 | [0024](adr/0024-suggest-tags-fallback.md) |
| 태그 alias | 현재 정규화 유지, alias map 보류 | 작성자 태그를 보존하고 유지비를 피함 | 전역 alias는 표시 태그를 canonical로 바꾸고 검색 필터까지 번짐 | [0025](adr/0025-tag-normalization-alias.md) |
| HTTP 노출 | localhost 전제, 인증 보류 | 로컬 데모 범위와 위험을 일치시킴 | bearer/OAuth는 범위 밖. 외부 노출 시 reverse proxy 인증 필요 | [0026](adr/0026-http-localhost-only.md) |
| 테스트 전략 | unit/API/schema contract + eval script | 빠른 기본 테스트와 실제 모델 검증을 분리 | Ollama를 pytest에 넣으면 느리고 flaky | [0028](adr/0028-test-strategy-schema-contract.md) |
| 설계 순서 | 설계 메모 검토 → TDD → 결정 시점 ADR | 구현 중 결정이 흩어지지 않게 함 | 코드부터 쓰고 나중에 ADR을 쓰면 대안·이유가 사라짐 | [0029](adr/0029-day5-design-first.md) |

### Day 4에서 특히 고민한 것

- **7개 tool이 8B에게 너무 많은가**: prefilter를 두면 선택은 쉬워지지만, 검색어 개선 같은 정당한 재선택을 막을 수 있다. 지금은 전체 tool을 보이고, 반복 감지는 loop가 맡는다.
- **검증을 얼마나 엄격하게 할까**: unknown 인자를 무시하면 루프는 덜 깨지지만 잘못된 호출을 숨긴다. strict를 유지하고 `allowed`를 에러에 넣어 모델이 고칠 수 있게 했다.
- **MCP를 어디까지 구현할까**: 실제 transport(stdio/SSE)까지 가면 별도 프로세스와 세션 디버깅이 필요하다. core를 유지하는 JSON-RPC adapter로 경계만 보여준다.
- **로그에 원문을 남길까**: 디버깅은 편하지만 본문·질문이 디스크에 남는다. `post_id`·`tag`·`limit`만 값으로 두고, `title`·`body`·`query`는 길이/해시만 남긴다.
- **AI 태그를 화면에 보여줄까**: 작성자가 쓴 태그와 AI 태그를 섞으면 사용자 의도가 바뀐다. 저장만 하고 검색에 선택적으로 쓴다.

## Day 5 — Agent에서 내가 결정한 것

| 결정 | 선택 | 이유 | 버린 대안 / 보류 | ADR |
|---|---|---|---|---|
| 요청 유형 | UI/API `intent` + LLM tool 선택 | 추가 classifier 호출 없이 유연성과 구조 신호를 함께 얻음 | 규칙 pre-classifier는 brittle, LLM classifier는 지금 이득이 작음, 고정 pipeline은 적응성 없음 | [0030](adr/0030-day5-request-intent.md) |
| Tool 선택 | native function calling + 7개 전체 | qwen3:8b 실제 호출로 동작 확인. prompt JSON fallback 불필요 | prefilter/embedding router는 재선택을 막고 복잡도 추가 | [0031](adr/0031-day5-default-model-seam.md) |
| 모델 표기 | `default` = 설정 모델, `None` = 코드 실행 | multi-model router/step policy seam을 남김 | 지금 full multi-model router는 eval 근거가 없음 | [0031](adr/0031-day5-default-model-seam.md) |
| Loop 종료 | step=LLM 호출 1회, 전역 8, 마지막은 tool 없이 finalize | 병렬 tool 호출과 답변 turn을 함께 셀 수 있고, 한도에서 에러만 주지 않음 | tool call 기준 step, hard stop, 무제한 | [0032](adr/0032-day5-loop-end.md) |
| 반복 호출 | run-level `CallLedger`, canonical args | 같은 호출의 공백/key 순서 차이를 잡고, 정당한 재검색은 허용 | exact args, tool 이름만, 결과 hash만 | [0033](adr/0033-day5-call-ledger.md) |
| Run 로그 / context | `logs/agent_runs.jsonl` + memory 100, tool 8000자/global 24000자 | 영속성·즉시 조회·원문 미저장을 동시에 얻음 | SQLite는 스키마 비용, memory only는 소실, tokenizer는 복잡도 | [0034](adr/0034-day5-agent-log-context.md) |
| 실패 답변 | `answer`/`partial`/`insufficient`/`error` + `can_continue` | 근거 없이 자연스러운 답을 만드는 환각을 막고, 관련 글만 있어도 partial로 보여줌 | 항상 LLM 답변, 템플릿만, 에러만 | [0035](adr/0035-day5-failure-answer.md) |
| write AI 점검 | `/api/agent/run` 1회 + `intent=writing_check` | 프론트 orchestration과 trace 분산을 막고, 저장은 기존 API가 담당 | tool 3개 개별 호출, 전용 `/api/posts/check`, 단계별 버튼 | [0036](adr/0036-day5-write-check.md) |
| 응답 계약 | 공통 envelope + route별 `result` | 공통 메타와 route별 payload를 분리해 RAG/Agent/writing_check를 함께 표현 | flattened union, RAG-compatible, minimal | [0037](adr/0037-day5-agent-response.md) |

### Day 5 구현 중 추가로 정한 것

- **`writing_check`의 `steps=3`은 LLM 호출 수가 아니라 tool 단계 수**다. workflow는 loop를 타지 않으므로 `RouteDecision.max_steps=3`과 응답 `steps=3`의 의미를 문서에 명시했다.
- **type validation**: `intent`, draft title/body, `post_id`가 문자열이 아니면 400. router에서 먼저 막는다.
- **per-step tool limit**: 한 step에서 3개를 넘는 tool call은 실행하지 않고 `NOT_EXECUTED` tool 응답을 남겨 assistant `tool_calls`와 메시지 순서를 보존한다.
- **run-level ledger/context/run log**를 실제 loop에 연결했다. tool 로그와 run 로그는 `trace_id`/`step`으로 이어진다.
- **일반 Agent evidence**: `search_posts`/`get_post`/`summarize_thread` 결과를 `sources`/`related`/`max_score`로 정리한다. `weekly_report`는 sources 없이 report 근거로 `answer`한다.
- **근거 없음**: LLM이 tool 없이 답하거나 검색 결과가 없으면 그 답변을 버리고 `insufficient` 고정 문구를 반환한다.
- **목록 tool 선택**: system prompt와 tool description에 “주제+기간 목록은 `search_posts`, 전체 활동량은 `weekly_report`”를 명시했다.
- **`post_summary`**: 제목이 불확실하면 `search_posts` 후보 → `RAG_MARGIN` 미만 차이면 `needs_choice` → 선택 `post_id`로 `summarize_thread`.
- **AI 도우미 역할**: “질문”은 Agent `auto`, “글 요약”은 `post_summary`, 글쓰기 “AI로 점검”은 `writing_check`. `/api/rag/ask`는 RAG 단독 호출·eval용으로 남긴다.
- **snippet과 요약 구분**: `search_posts`의 160자 snippet은 미리보기다. 요약은 `summarize_thread` 결과만 쓰고, top1 대비 `AGENT_SEARCH_MARGIN=0.15` 미만 결과는 tool 단계에서 제외한다.

## 구현 중 발견하고 고친 것

| 문제 | 발견 | 수정 |
|---|---|---|
| `model="default"`가 실제 API에 그대로 전송돼 404 | live `auto` 호출 | `llm.chat`/`chat_tools`가 `default`를 `config.LLM_MODEL`로 해석. 회귀 테스트 2개 |
| step당 tool 3개 초과 시 tool 응답이 없어 메시지 순서가 깨짐 | loop 경계 검토 | 초과분 `NOT_EXECUTED` 응답. 테스트 추가 |
| context global 초과 시 오래된 tool 결과가 그대로 남음 | loop 통합 | `apply_budget`이 오래된 결과를 `post_ids`/`summary` stub으로 교체 |
| 무관한 검색 결과가 sources에 포함 | “문맥 교환” 질문 live | top1 대비 0.15 미만 제외. `AGENT_SEARCH_MARGIN` |
| snippet을 “요약”이라고 부름 | “이틀 전 문맥 교환 글 요약” live | system prompt에 미리보기/요약 규칙, `summarize_thread` 강제, live 재확인 |
| 날짜·목록 질문이 RAG로 가 `insufficient` | “이틀 전 문맥 교환 글” live | AI 도우미 “질문”을 Agent `auto`로 전환. RAG API는 유지 |
| write 화면 중복 요청 | 프론트 검토 | `checkInFlight`/`saveInFlight` guard, 버튼 비활성화 |

## 현재 검증 상태

- 전체 pytest: **345개 통과**
- 문서 링크·함수 카탈로그: **174개 OK**
- Agent eval: **5/5 통과** (79.9초)
  - RAG 목록: `search_posts(query="RAG", days=7)` → sources 5
  - 문맥 교환: `search_posts(query="문맥 교환 비용")` → sources 5
  - 주간 활동: `weekly_report(days=7)` → answer
  - 무관 질문: tool 없이 `insufficient`
  - 글 요약: `needs_choice` + 후보
- 통합 테스트 3개: 실제 registry + 임시 DB, LLM만 fake
  - listing → sources
  - post_summary → needs_choice → 선택 요약
  - writing_check → duplicate/title/tags → 저장
- 현재 DB: 글 54개, 청크 164개

## 아직 남은 고민

- **8B tool 선택의 비결정성**: eval 5/5는 작은 표본이다. Gemini 전환 후 같은 eval을 반복해야 한다. 모델을 바꿔도 후보 판정·반복 감지·상태 코드는 코드가 가져야 한다.
- **응답 지연**: 요약 LLM 하나가 14~22초, 목록 Agent가 40초 안팎인 경우가 있었다. production 모델·프롬프트·tool 호출 수를 함께 봐야 한다.
- **`sources`가 실제 인용 refs가 아님**: 현재는 tool 결과 전체를 sources로 넣는다. final LLM이 실제 사용한 `used_refs`를 받으려면 finalization 계약을 바꿔야 한다.
- **자유 질문에 요약 후보 통합은 보류**: `summary_candidates` tool + `needs_choice` terminal result + `selected_post_id` 후속 요청이 필요하다. 지금은 “글 요약” 버튼을 deterministic fallback으로 둔다. 버튼은 발견성이 낮으므로, 새 경로가 안정화되면 제거하는 것이 UX상 자연스럽다.
- **정확한 제목 요약**: RAG의 exact-title `answer_post_summary`와 Agent의 `search_posts` 경로가 다르다. UI가 Agent로 바뀌면서 exact-title 요약의 안정성을 별도로 확인해야 한다.
- **요약의 의미**: “관련 글 요약”이 한 글 선택인지, 여러 글 각각 요약인지, 주제 종합 요약인지 정책이 더 필요하다.
- **후보 `comment_count`**: post_summary 후보에 아직 댓글 수가 없다.
- **MCP transport**: HTTP JSON-RPC adapter만 있고 stdio/SSE·세션·인증은 없다.
- **HTTP 보안**: `/api/tools*`, `/mcp`, `/api/agent/*`는 localhost 전제이며 인증이 없다.
- **context 예산**: tokenizer가 아니라 글자 수 근사치다. 모델이 바뀌면 재조정해야 한다.
- **최종 답변의 tool 목록 UI**: envelope에는 `tools_used`가 있지만 화면에 항상 표시하지는 않는다.

## 팀원에게 설명할 때의 흐름

1. **문제**: 게시판 글을 AI가 안전하게 검색·요약·점검하게 하려면 tool 계약과 Agent loop가 필요했다.
2. **Day 4**: tool 7개, strict validation, 구조화 에러, MCP adapter, redacted log, context 경계를 먼저 고정했다.
3. **Day 5**: 별도 classifier 대신 intent + native tool calling. loop는 step/반복/context를 코드로 제한하고, 실패는 status로 나눴다.
4. **결정적 부분과 LLM 부분을 분리**: 후보 판정, 반복 감지, context, 상태 코드는 코드. tool 선택과 자연어 답변은 LLM.
5. **실제로 발견한 문제**: default model 404, tool overflow 메시지 순서, snippet-as-summary, RAG의 날짜/목록 한계. 모두 테스트와 live eval로 재확인했다.
6. **남은 것**: 8B/Gemini 비교, used_refs, summary_candidates 통합, exact-title 요약, eval 확장.

## 참고 문서

- [설계](../README.md) · [Day 5 설계 메모](plans/day5-agent-design.md) · [검증 기록](verification.md) · [백로그](backlog.md)
- ADR: [0018](adr/0018-custom-tool-validation.md) · [0019](adr/0019-mcp-adapter.md) · [0020](adr/0020-tool-call-log.md) · [0021](adr/0021-search-posts-modes.md) · [0022](adr/0022-agent-context-limit.md) · [0023](adr/0023-duplicate-levels.md) · [0024](adr/0024-suggest-tags-fallback.md) · [0025](adr/0025-tag-normalization-alias.md) · [0026](adr/0026-http-localhost-only.md) · [0027](adr/0027-strict-validation-allowed.md) · [0028](adr/0028-test-strategy-schema-contract.md) · [0029](adr/0029-day5-design-first.md) · [0030](adr/0030-day5-request-intent.md) · [0031](adr/0031-day5-default-model-seam.md) · [0032](adr/0032-day5-loop-end.md) · [0033](adr/0033-day5-call-ledger.md) · [0034](adr/0034-day5-agent-log-context.md) · [0035](adr/0035-day5-failure-answer.md) · [0036](adr/0036-day5-write-check.md) · [0037](adr/0037-day5-agent-response.md)
