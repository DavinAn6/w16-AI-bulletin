# Day 5는 default 모델 + native function calling으로 시작하고 multi-model seam을 남긴다

- 상태: 확정
- 날짜: 2026-12-14
- 관련: [설계](../design.md), [Day 5 설계 메모](../plans/day5-agent-design.md), [ADR-0030](0030-day5-request-intent.md)

## Context

- 목표는 나중에 여러 모델을 비용/품질에 따라 라우팅하는 것이다.
- 하지만 지금 바로 multi-model router, per-step router, quality gate를 모두 구현하면 복잡도가 크다.
- 나중에 loop/selector를 다시 뜯지 않으려면 model/None 결정을 경계로 분리해야 한다.
- tool 7개에는 별도 tool prefilter가 필요 없다. native function calling이 가장 단순하다.

## Decision

- `RouteDecision`을 도입한다.
  - `route`: `agent` | `workflow` | `deterministic` | `reject`
  - `workflow`: 고정 workflow 이름 또는 None
  - `initial_model`: `"default"` | `"small"` | `"medium"` | `"large"` | None
  - `step_policy`: step 종류별 model/None 규칙
  - `tool_hint`: soft tool 후보
  - `max_steps`: 이 route의 LLM turn 상한
  - `reason`: 결정 이유
- `model="default"`는 설정된 chat model을 쓴다는 뜻이다.
- `model=None`은 LLM 없이 코드가 deterministic tool을 실행한다는 뜻이다.
- 현재 `DefaultRouter`는 `route=agent`, `initial_model="default"`, `step_policy`의 tool/planning/final을 `"default"`, deterministic을 `None`으로 둔다.
- `StepPolicy`가 step 종류에 따라 model/None을 결정한다. 현재는 모두 default/None이다.
- `LlmToolSelector`는 native function calling으로 tool 7개 전체를 본다. `tool_hint`는 soft constraint다. 별도 tool prefilter/classifier는 없다.
- `Escalator`는 현재 no-op이지만 `escalated`, `from`, `to`, `reason` 로그를 남긴다.
- 나중에 `ModelRouter`/`StepPolicy`가 small/medium/large를 채워도 loop/selector는 그대로 쓴다.

## Considered Options

- **지금 full multi-model router 구현**: 비용/품질 eval이 없어 추측이 된다.
- **model/None을 loop에 하드코딩**: 나중에 router를 넣으려면 loop를 뜯어야 한다.
- **native function calling + default model + seam**: 채택. 현재 단순성과 미래 확장을 모두 얻는다.
- **prompt JSON selector**: provider 독립이지만 JSON 파싱 실패가 추가된다. 지금은 native를 우선한다.

## Consequences

- 현재 동작은 단일 default 모델이다.
- `RouteDecision`과 `StepPolicy`라는 작은 구조가 추가된다.
- 나중에 multi-model router/quality gate를 넣을 때 loop/selector를 재작성하지 않아도 된다.
- native function calling이 provider에서 지원되는지는 구현 전에 실제 호출로 확인한다.
- tool 7개에는 prefilter를 두지 않는다. tool 수가 커지면 router 앞에 tool retrieval을 추가한다.
