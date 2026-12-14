# Day 5 실패 답변은 status 기반 best-effort로 만든다

- 상태: 확정
- 날짜: 2026-12-14
- 관련: [설계](../design.md), [Day 5 설계 메모](../plans/day5-agent-design.md), [ADR-0032](0032-day5-loop-end.md), [ADR-0034](0034-day5-agent-log-context.md)

## Context

- tool 오류, 근거 없음, MAX_STEPS, 반복 호출, context truncation이 각각 다르게 끝난다.
- 근거가 없는데 LLM이 답하면 환각이 생긴다.
- 반대로 관련 글(related)이 있는데 “직접 답이 없습니다”만 반환하면 사용자는 글이 없는 줄 안다.
- 원문 예외를 사용자에게 노출하면 안 된다.

## Decision

- 응답 `status`를 네 가지로 둔다.
  - `answer`: direct sources가 있는 정상 답변
  - `partial`: 일부 근거/관련 글만 있거나, tool 실패/truncation으로 완전하지 않음
  - `insufficient`: sources도 related도 없어 답할 근거가 없음
  - `error`: tool/LLM 인프라 실패로 답을 만들 수 없음
- `partial`:
  - direct sources가 있으면 finalize LLM 1회로 근거 답변 + 한계 명시
  - **related만 있으면 LLM 없이 고정 문구**로 “직접 답은 아니지만 참고 글은 있다” + related 반환
  - `stop_reason`(max_steps, repeated_call, tool_error, context_truncated)과 `can_continue`를 포함
- `insufficient`:
  - sources/related가 모두 없을 때만
  - LLM 없이 고정 거절 문구
- `error`:
  - tool/LLM 인프라 실패로 유용한 근거가 없을 때
  - 안전한 고정 메시지 + `error_code`, `tools_failed`
  - 원문 예외/스택은 노출하지 않음
- `tools_used`는 성공한 tool, `tools_failed`는 실패한 tool/error code로 분리한다.
- finalize LLM에는 “제공된 근거만 사용하고, 부족하면 부족하다고 말하라”는 제약을 넣는다.

## Considered Options

- **항상 LLM 답변**: 근거 없이도 자연스러운 답을 만들지만 환각 위험이 크다.
- **템플릿만**: 안전하지만 근거가 있을 때 정보 손실이 크다.
- **에러만**: 구현은 단순하지만 사용자 경험이 나쁘다.
- **status 기반 best-effort**: 채택.

## Consequences

- related만 있는 “안녕” 사례는 `insufficient`가 아니라 `partial`로 표시되고, related가 유지된다.
- 근거 없음/인프라 실패에는 LLM을 부르지 않아 환각을 줄인다.
- actual listing/filter 질문은 이 정책만으로 해결되지 않는다. `search_posts(days/tag/keyword)`로 라우팅하는 Agent 경로가 별도로 필요하다.
- grading/answer LLM의 비결정성은 남는다. status는 evidence 기준으로 결정되지만, direct/case 판정 자체가 흔들리면 partial/answer 경계는 여전히 달라질 수 있다.
