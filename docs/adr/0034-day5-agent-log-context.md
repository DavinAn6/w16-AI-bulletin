# Agent run 로그는 JSONL, context는 per-tool + global char budget으로 제한한다

- 상태: 확정
- 날짜: 2026-12-14
- 관련: [설계](../design.md), [Day 5 설계 메모](../plans/day5-agent-design.md), [ADR-0032](0032-day5-loop-end.md), [ADR-0033](0033-day5-call-ledger.md)

## Context

- registry tool 로그(`logs/tool_calls.jsonl`)는 있지만 Agent run 단위 로그는 없다.
- Agent는 여러 step의 tool 결과를 messages에 누적하므로 context가 커진다.
- `agent/context.py`는 tool 결과 하나를 8000자로 제한하지만, 여러 step이 쌓이면 global 예산이 필요하다.
- run 로그와 tool 로그를 `trace_id`로 연결해야 디버깅할 수 있다.
- DB 통계 요구는 아직 없고, JSONL이 단순하다.

## Decision

### Run 로그

- `logs/agent_runs.jsonl`에 **run 1개당 1줄** append한다. (step 배열 포함)
- 메모리 deque(최근 100 run)로 API 즉시 조회를 지원한다.
- `trace_id`, `at`, `route`, `model`, `steps`, `tools_used`, `status`, `stop_reason`, `duration_ms`, `context_chars`, `truncated`, `escalated`를 기록한다.
- step 항목: `step`, `tool`, `args_summary`, `ok`, `error`, `duration_ms`, `model`.
- 요청/본문/답변 원문은 저장하지 않는다. 길이/해시/출처 ID만 남긴다.
- JSONL은 `AGENT_LOG_MAX_BYTES`/`AGENT_LOG_BACKUP_COUNT`로 rotation한다.
- tool 로그와 run 로그는 같은 `trace_id`/`step`으로 연결한다.

### Context budget

- per-tool: `AGENT_TOOL_MAX_CHARS=8000`으로 tool 결과 하나를 제한한다.
- global: `AGENT_CONTEXT_MAX_CHARS=24000`을 두고 **매 LLM 호출 전** messages 길이를 검사한다.
- global 초과 시:
  1. system/user/finalization 메시지는 유지한다.
  2. 오래된 tool 결과부터 제거한다.
  3. 제거한 결과는 `{tool, post_ids, summary}` stub으로 남긴다.
  4. 그래도 초과하면 남은 tool 결과를 추가로 축소한다.
- `context_truncated=true`, `context_chars_before/after`, `dropped_tool_calls`를 로그에 남긴다.
- 잘린 근거 때문에 답이 부족하면 `partial`/`insufficient`로 반환할 수 있다.
- tokenizer 기반 정확한 계산은 필요해지면 추가한다. 지금은 글자 수 근사치를 쓴다.

## Considered Options

- **SQLite run 로그**: 조회/통계에 강하지만 스키마·마이그레이션이 필요하다. 통계 요구가 생기면 재검토.
- **memory only**: 재시작 시 소실.
- **stdout only**: 앱에서 조회하기 어렵다.
- **per-tool만**: step 누적으로 context가 커진다.
- **token 기반**: 정확하지만 tokenizer 의존성·복잡도가 추가된다.
- **JSONL + global char budget**: 채택.

## Consequences

- run 로그는 영속적이고 `trace_id`로 tool 로그와 연결된다.
- API는 메모리 최근 100 run을 조회하고, JSONL은 파일로 남는다.
- global trim은 오래된 tool 결과를 잃을 수 있으므로 stub과 truncated 메타가 필요하다.
- 글자 수 예산은 모델 tokenizer와 정확히 일치하지 않는다. 운영 모델이 바뀌면 예산을 재조정한다.
