# Day 5 Agent 설계 메모 (검토용)

- 상태: 설계 확정 · 구현 완료
- 목표: 게시판 tool을 사용하는 Agent 루프 + 통합 시나리오
- 원칙: **LLM이 판단하고, Agent loop가 실행·제한한다.** tool/API/MCP는 이미 있는 registry를 재사용한다.

## 1. 요청 유형

| 유형 | 예 | 필요한 tool |
|---|---|---|
| 게시판 질문 | "문맥 교환 비용 관련 글 찾아줘" | `search_posts`, `get_post` |
| 글 작성 점검 | "이 글 올리기 전에 중복/제목/태그 봐줘" | `detect_duplicate`, `suggest_title`, `suggest_tags` |
| 글 상세/요약 | "이 글 요약해줘" | `get_post`, `summarize_thread` |
| 주간 리포트 | "이번 주 뭐가 올라왔어?" | `weekly_report` |
| 무관/거절 | "고양이 사료 추천해줘" | 없음 |

**결정**: 별도 classifier/router를 두지 않는다. UI/API는 선택적으로 `intent`를 보내고(`auto`, `writing_check`, `post_summary`, `weekly_report`, `question`), 자유 채팅은 `auto`로 LLM이 tool을 고른다. `intent`는 hard route가 아니라 hint다. ([ADR-0030](../adr/0030-day5-request-intent.md))

### 제목 없는 글 요약

정확한 제목이 없을 때는 제목을 추측하지 않고 **검색 후보 선택**으로 간다.

```text
질문
→ search_posts(질문, limit=5)
→ 후보 확인
   ├─ 후보 1개 또는 top1이 명확 → summarize_thread(post_id, scope)
   └─ 후보 여러 개/점수 비슷 → needs_choice
        → 사용자 선택
        → summarize_thread(선택된 post_id, scope)
```

- 후보: `post_id`, `title`, `score`, `comment_count`
- 선택 응답: `mode="needs_choice"`, `message`, `candidates`
- 선택 후: `pending_candidates`/UI 버튼에서 `post_id` 확정
- 정확한 제목 매칭은 fallback으로 유지한다.

**결정**: `RAG_MARGIN`(기본 0.05) 이상 top1이 앞서면 자동 요약, 아니면 `needs_choice`. 선택 UI는 AI 도우미 화면의 "글 요약" 버튼과 후보 버튼에 둔다.

## 2. Tool 선택 방식

**결정**: native function calling으로 tool 7개 전체를 LLM에 보인다. `tool_hint`는 soft constraint로만 쓴다. tool prefilter/embedding router는 두지 않는다. provider가 tool calling을 지원하는지는 구현 전에 실제 호출로 확인한다. ([ADR-0031](../adr/0031-day5-default-model-seam.md))

**model 표기**: `model="default"`는 설정된 chat model, `model=None`은 LLM 없이 코드가 deterministic tool 실행.

**향후 router seam**: `RouteDecision {route, workflow, initial_model, step_policy, tool_hint, reason}` 경계를 둔다. 현재는 `DefaultRouter`가 default/None만 반환한다. 나중에 `ModelRouter`/`StepPolicy`가 small/medium/large를 채워도 loop/selector는 그대로 쓴다. **모델 라우팅 router와 tool selector는 별개**다.

## 3. 루프와 종료

**결정**: [ADR-0032](../adr/0032-day5-loop-end.md)

- step = LLM 호출 1회. 전역 hard cap `MAX_STEPS=8`, `RouteDecision.max_steps`로 route별 상한
  - 기본 5, writing_check 3, post_summary 2, simple_qa 4, complex_qa 8
- 한 step에서 최대 `MAX_TOOL_CALLS_PER_STEP=3` tool call
- messages/tool 결과는 step 간 공유
- 종료 조건:
  1. LLM이 tool call 없이 최종 답변
  2. `MAX_STEPS` 도달 → 마지막 호출은 tool 없이 finalize
  3. run-level `CallLedger`에서 같은 `(tool, normalized_args)` 반복 → 상태 기반으로 skip/finalize
     - 성공 후 반복: 실행하지 않고 finalize
     - 오류 후: 1회 재시도 허용, 2회째 오류면 finalize
     - `result_hash`는 보조 로그(`possible_exhaustion`)로만
- 마지막 finalize에서 tool 요청/빈 응답/형식 위반이면 `partial`/`insufficient`, `stop_reason=max_steps`, `can_continue=true`
- 오류 처리:
  - `INVALID_ARGUMENTS` → allowed를 보고 인자 수정 재시도
  - `POST_NOT_FOUND` → 검색으로 대체
  - `LLM_BAD_OUTPUT` → 해당 tool 결과 없이 진행
  - `TOOL_FAILED` → 중단 또는 대체 답변

## 4. 로그와 context

**결정**: [ADR-0034](../adr/0034-day5-agent-log-context.md)

- `trace_id` 하나로 run 전체를 묶고, tool 호출마다 `step`을 붙인다.
- registry는 이미 redacted JSONL 호출 로그를 남긴다.
- Agent run 로그는 `logs/agent_runs.jsonl`에 run 1개당 1줄 append + 메모리 최근 100개.
  - `trace_id`, `route`, `model`, `steps`, `tools_used`, `status`, `stop_reason`, `duration_ms`, `context_chars`, `truncated`, `escalated`
  - 요청/답변 원문은 저장하지 않고 길이/해시/출처 ID만 남긴다.
- context는 `AGENT_TOOL_MAX_CHARS=8000`(tool 하나) + `AGENT_CONTEXT_MAX_CHARS=24000`(messages 전체).
  - global 초과 시 오래된 tool 결과부터 제거하고 stub/truncated 메타를 남긴다.
  - system/user/finalization 메시지는 유지한다.
  - tokenizer 기반은 필요해지면 추가한다.

## 5. 최종 답변

**결정**: [ADR-0035](../adr/0035-day5-failure-answer.md)

- `status`: `answer` | `partial` | `insufficient` | `error`
- `answer`: direct sources가 있는 정상 답변
- `partial`: 일부 근거/관련 글만 있음, tool 실패/truncation. direct sources가 있으면 finalize LLM 1회, related만 있으면 fixed 문구
- `insufficient`: sources/related 모두 없음. LLM 없이 고정 거절
- `error`: tool/LLM 인프라 실패. 안전한 메시지 + `error_code`/`tools_failed`
- `tools_used`(성공)와 `tools_failed`(실패/코드) 분리
- `stop_reason`, `can_continue` 포함
- 게시판 글의 계획/의견을 자기 말처럼 하지 않는다. 기존 답변 말투 규칙을 재사용한다.

## 6. 통합 시나리오

```text
글 작성 화면
→ "AI로 점검"
→ POST /api/agent/run {intent:"writing_check", draft}
→ RequestRouter: workflow=writing_check
→ detect_duplicate (None) → suggest_title (small) → suggest_tags (small)
→ 통합 응답: duplicate, titles, tags, tools_used, tools_failed, trace_id
→ 사용자가 후보 확인/클릭 후 저장 (POST /api/posts)
```

**결정**: [ADR-0036](../adr/0036-day5-write-check.md) Agent 1회 호출, 저장은 기존 API가 담당.

## 7. 테스트

- fake LLM/tool로 루프 unit 테스트
- MAX_STEPS, 반복 감지, 오류 복구 테스트
- 통합 시나리오 mock 테스트
- 목록/필터 질문: "이번 주 RAG 관련 글 있어?" → `search_posts(days=7, tag="rag")` → 글 목록
- 실제 Ollama/Gemini는 eval 스크립트로 분리

## 8. 응답 계약

**결정**: [ADR-0037](../adr/0037-day5-agent-response.md)

- 공통 envelope: `trace_id`, `status`, `route`, `workflow`, `tools_used`, `tools_failed`, `stop_reason`, `can_continue`, `steps`, `elapsed_ms`, `error`
- `result`: route별 payload
  - general: `answer`, `sources`, `related`, `cases`, `max_score`
  - writing_check: `duplicate`, `titles`, `tags`
- HTTP: semantic status 200, 요청 오류 400, 인프라 오류 502/500
- 원문 예외/스택은 응답에 넣지 않는다.

## 9. 검토 순서 (완료)

1. 요청 유형 분류
2. tool 선택 방식
3. 루프 종료/MAX_STEPS
4. 반복 호출 감지
5. 로그 저장
6. 실패 시 최종 답변
7. write 화면 연결
8. API 응답 계약
