# Agent HTTP 응답은 공통 envelope + route별 result로 둔다

- 상태: 확정
- 날짜: 2026-12-14
- 관련: [설계](../design.md), [Day 5 설계 메모](../plans/day5-agent-design.md), [ADR-0035](0035-day5-failure-answer.md), [ADR-0036](0036-day5-write-check.md)

## Context

- `/api/agent/run`은 아직 501이고 응답 계약이 없다.
- 기존 `/api/rag/ask`는 `{answer, mode, sources, related, cases, max_score}`를 반환한다.
- Agent는 `status`, `tools_used`, `tools_failed`, `stop_reason`, `trace_id`가 추가로 필요하다.
- writing_check workflow는 `answer` 대신 `duplicate`, `titles`, `tags`를 반환한다.
- route마다 payload가 다른데 공통 메타는 항상 필요하다.

## Decision

- 공통 envelope를 둔다.
  - `trace_id`
  - `status`: `answer` | `partial` | `insufficient` | `error`
  - `route`: `agent` | `workflow` | `deterministic` | `reject`
  - `workflow`: workflow 이름 또는 null
  - `tools_used`: 성공한 tool 이름 목록
  - `tools_failed`: `{tool, code, message}` 목록
  - `stop_reason`: `final` | `max_steps` | `repeated_call` | `tool_error` | `context_truncated` | `no_results`
  - `can_continue`: bool
  - `steps`: LLM 호출 수
  - `elapsed_ms`
  - `error`: `{code, message}` 또는 null (인프라/요청 오류)
- route별 payload는 `result`에 둔다.
  - general: `answer`, `sources`, `related`, `cases`, `max_score`
  - writing_check: `duplicate`, `titles`, `tags`
  - error/insufficient: `result`는 null 또는 `{answer, related}` (정책에 따름)
- `sources`/`related`/`cases` 항목: `post_id`, `title`, `score`, `source_type`, `snippet`.
- HTTP:
  - semantic status(`answer`/`partial`/`insufficient`)는 200
  - 요청 오류는 400
  - 인프라 오류는 502/500
- 원문 예외/스택은 응답에 넣지 않는다.

## Considered Options

- **flattened union**: UI는 단순하지만 route별 필드가 최상위에 섞인다.
- **RAG-compatible**: 기존 UI 재사용은 쉽지만 `mode`/`status` 중복과 writing_check payload 불일치가 생긴다.
- **minimal**: `trace_id/status/answer`만 두면 sources/tool/candidate 정보가 사라진다.
- **공통 envelope + result**: 채택. 공통 메타와 route별 payload를 분리한다.

## Consequences

- UI는 `data.result`를 route에 따라 읽는다.
- 새 workflow를 추가해도 공통 메타는 그대로다.
- 기존 RAG `/api/rag/ask`는 `mode` 기반 계약을 유지하고, Agent는 `status` 기반 계약을 쓴다.
- `tools_failed`와 `error`를 분리해 tool 실패와 인프라 실패를 구분한다.
- `trace_id`로 Agent run 로그와 tool 로그를 연결한다.
