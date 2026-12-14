# Day 5 반복 호출은 run-level CallLedger로 감지한다

- 상태: 확정
- 날짜: 2026-12-14
- 관련: [설계](../design.md), [Day 5 설계 메모](../plans/day5-agent-design.md), [ADR-0032](0032-day5-loop-end.md)

## Context

- 같은 tool을 같은 args로 반복하면 비용만 쓰고 진전이 없다.
- exact 문자열 비교는 key 순서/공백 차이를 놓친다.
- tool 이름만 비교하면 검색어 개선 같은 정당한 재호출을 막는다.
- 오류 후 재시도는 필요할 수 있다.
- 모델을 escalate할 때도 같은 실패 호출을 반복하지 않도록 호출 기록이 필요하다.

## Decision

- `CallLedger`를 **run-level state**로 둔다. small/large 모델이 같은 ledger를 본다.
- key는 `(tool, canonical_json(arguments))`다.
  - object key 정렬
  - 문자열 앞뒤 공백 제거, 내부 연속 공백 축약
  - 배열 순서 유지
  - 값의 대소문자는 원칙적으로 유지
  - `query`/`keyword`/`tag`는 per-tool로 casefold·공백 축약 허용
- ledger entry: `attempts`, `last_status`, `last_error`, `result_hash`.
- 호출 전 판정:
  - key가 없으면 실행
  - 이전 성공 + 같은 key → 실행하지 않고 finalize
  - 이전 오류 + `attempts == 1` → 1회 재시도 허용
  - 이전 오류 + `attempts >= 2` → 실행하지 않고 finalize
- `result_hash`는 보조 신호다.
  - 같은 결과 hash가 다른 key에서 반복되면 로그에 `possible_exhaustion`을 남긴다.
  - 이것만으로 hard stop하지 않는다.
- escalation:
  - `continue`: ledger를 그대로 넘긴다.
  - `clean_replan`: verified results와 attempted-call 요약을 넘긴다. 원본 오염 messages는 버린다.
- finalize 시 `stop_reason="repeated_call"`, `can_continue=true`.

## Considered Options

- **exact args**: 공백/key 순서 차이를 놓친다.
- **tool 이름만**: 검색어 개선을 막는다.
- **결과 hash만**: 다른 검색어가 같은 top 결과를 내는 정당한 경우를 막는다.
- **run-level ledger + normalized args + status**: 채택.

## Consequences

- 반복 감지가 step-local이 아니므로 escalation 후에도 유지된다.
- 성공한 호출은 재실행하지 않고 기존 결과를 재사용한다.
- 오류 후 재시도는 1회로 제한된다.
- ledger를 직렬화할 수 있어야 clean replan에서 요약해 넘길 수 있다.
- `result_hash`는 로그/분석용 보조 신호이며, 단독 중단 조건이 아니다.
