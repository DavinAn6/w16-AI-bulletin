# Day 5 loop는 LLM turn 기준으로 세고 마지막 turn은 tool 없이 finalize한다

- 상태: 확정
- 날짜: 2026-12-14
- 관련: [설계](../design.md), [Day 5 설계 메모](../plans/day5-agent-design.md), [ADR-0031](0031-day5-default-model-seam.md)

## Context

- `MAX_STEPS=5`일 때 무엇을 1 step으로 셀지 정해야 한다.
- native function calling은 한 응답에서 tool call을 여러 개 반환할 수 있다.
- step 간 messages/context는 공유된다. 마지막 step은 이전 tool 결과를 본다.
- 마지막 step에서도 모델이 “tool을 더 호출하고 싶다”는 출력을 할 수 있다.
- 한도 도달 시 에러만 반환하면 사용자 경험이 나쁘다.

## Decision

- **step = LLM 호출 1회**로 센다. tool 실행은 step에 포함한다.
- `RouteDecision.max_steps`로 route별 상한을 두고, 전역 `MAX_STEPS=8` hard cap을 넘지 않는다.
  - 기본 5, writing_check 3, post_summary 2, simple_qa 4, complex_qa 8.
- 한 step에서 최대 `MAX_TOOL_CALLS_PER_STEP=3`개의 tool call을 실행한다.
- messages/tool 결과는 step 간에 공유한다.
- `MAX_STEPS=5`에 도달하면 **마지막 LLM 호출은 tool 없이** 수행한다.
  - `tools`를 빼거나 `tool_choice="none"`을 사용한다.
  - “지금까지 근거로만 답하고, 부족하면 부족하다고 말하라”는 finalization 프롬프트를 넣는다.
  - 모델이 텍스트로 tool 호출을 흉내 내도 실행하지 않는다.
- 마지막 출력이 tool 요청/빈 응답/형식 위반이면 `partial` 또는 `insufficient`로 반환한다.
  - `stop_reason="max_steps"`
  - `can_continue=true`로 두어 사용자가 이어서 요청할 수 있게 한다.
- 같은 `(tool, normalized_args)`가 반복되면 실행하지 않고 finalize한다.
  - `stop_reason="repeated_call"`.
- `MAX_STEPS`에 도달하기 전에도 final answer(no tool call)가 나오면 종료한다.

## Considered Options

- **tool call 기준 step**: 병렬 tool 호출에 불리하고, 답변 생성 turn을 세기 어렵다.
- **hard stop**: 구현은 단순하지만 사용자에게 에러만 준다.
- **무제한**: 루프/비용 폭주 위험.
- **LLM turn 기준 + forced final**: 채택.

## Consequences

- 마지막 step은 이전 tool 결과를 모두 볼 수 있다. 그래서 “더 tool을 부르고 싶다”는 출력이 나올 수 있다.
- tools를 제거한 finalization 호출로 그 출력을 **실행하지 않고** 답변/부분 답변으로 바꾼다.
- finalization 프롬프트와 응답 검증이 필요하다.
- context가 길면 `agent/context.py`의 길이 제한을 먼저 적용한다.
- 사용자가 `can_continue=true`를 보고 이어서 요청하면 새 run으로 처리한다.
