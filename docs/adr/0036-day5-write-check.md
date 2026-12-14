# write 화면 AI 점검은 `/api/agent/run` + `intent=writing_check`로 호출한다

- 상태: 확정
- 날짜: 2026-12-14
- 관련: [설계](../design.md), [Day 5 설계 메모](../plans/day5-agent-design.md), [ADR-0030](0030-day5-request-intent.md), [ADR-0031](0031-day5-default-model-seam.md)

## Context

- write 화면의 “AI로 점검”은 아직 placeholder다.
- 필요한 tool은 `detect_duplicate`, `suggest_title`, `suggest_tags`다.
- 프론트가 tool 3개를 각각 호출하면 orchestration·부분 실패·로그가 분산된다.
- 전용 `/api/posts/check`를 만들면 Agent의 writing_check workflow와 중복된다.
- `intent`/`workflow`를 구조 신호로 쓰기로 한 결정이 이미 있다.

## Decision

- write 화면은 **`POST /api/agent/run` 한 번**을 호출한다.
  - body: `{"intent":"writing_check","draft":{"title":"...","body":"..."}}`
- RequestRouter는 `intent=writing_check` + `draft`를 보고 `workflow=writing_check`로 라우팅한다.
- workflow는 고정 순서로 실행한다.
  1. `detect_duplicate(title, body)` — model=None (임베딩/threshold)
  2. `suggest_title(body)` — small/default model
  3. `suggest_tags(title, body)` — small/default model
  4. 코드가 결과를 조립
- 응답은 `status`, `duplicate`, `titles`, `tags`, `tools_used`, `tools_failed`, `trace_id`를 포함한다.
- 저장은 기존 `POST /api/posts`가 따로 담당한다. AI 점검은 저장하지 않는다.
- UI는 점검 중 버튼을 비활성화하고, 후보를 카드/버튼으로 보여준다. 후보 클릭 시 제목/태그 입력에 채울 수 있다.
- 일부 tool이 실패해도 `partial`로 나머지 결과를 보여주고, 저장을 막지 않는다.

## Considered Options

- **tool 개별 호출 3개**: Agent 없이 가능하지만 프론트 orchestration과 trace 분산이 생긴다.
- **전용 `/api/posts/check`**: 프론트는 단순하지만 Agent workflow와 중복된다.
- **단계별 버튼**: 호출 제어는 좋지만 UI가 복잡해지고 통합 시나리오가 분산된다.
- **Agent 1회 호출**: 채택. 하나의 trace로 workflow와 결과를 묶는다.

## Consequences

- write 화면은 모델/step policy를 모르고 intent/draft만 보낸다.
- writing_check는 LLM tool 선택 없이 고정 workflow로 실행된다.
- workflow는 LLM loop를 타지 않으므로 응답의 `steps=3`은 LLM 호출 수가 아니라 고정 tool 단계 수다. `RouteDecision.max_steps=3`은 ADR-0032 route 표와 맞춘 상한이다.
- multi-model이 되면 router가 title/tags 단계에 small/medium을 지정할 수 있고, write 화면은 그대로다.
- `/api/agent/run`이 아직 501이면 먼저 Agent workflow를 구현해야 한다.
- 부분 실패 응답과 후보 UI가 필요하다.
