# Day 5 요청 유형은 UI/API intent와 LLM tool 선택으로 처리한다

- 상태: 확정
- 날짜: 2026-12-14
- 관련: [설계](../design.md), [Day 5 설계 메모](../plans/day5-agent-design.md), [ADR-0029](0029-day5-design-first.md)

## Context

- 규칙 기반 pre-classifier는 날짜·리포트·초안 같은 표현을 전부 나열해야 하고, 패러프레이즈에 취약하다.
- LLM classifier call은 같은 모델·같은 정보라면 호출만 한 번 더하는 경우가 많다.
- 지금은 모델이 하나이고 tool이 7개라 router/classifier의 비용 대비 이득이 작다.
- 하지만 나중에 모델 라우팅 표/eval이 생기면 classifier/router를 붙일 수 있어야 한다.

## Decision

- 지금은 별도 classifier/router를 두지 않는다.
- 이 결정은 **모델 라우팅용 classifier/router를 없앤다**는 뜻이 아니다. 지금은 모델이 하나라 라우팅 대상이 없을 뿐이다.
- 모델 라우팅과 tool 선택은 다른 층이다.
  - 모델 라우팅: 어떤 모델이 답할지
  - tool 선택: 선택된 모델이 어떤 tool을 쓸지
- UI/API는 선택적으로 `intent`를 보낸다.
  - `auto`, `writing_check`, `post_summary`, `weekly_report`, `question`
- 자유 채팅은 `intent="auto"`로 두고 LLM이 tool을 선택한다.
- `intent`는 hard route가 아니라 **tool hint**로 쓰고, LLM이 최종 선택한다.
- 요청 유형은 UI intent 또는 tool 호출 결과로 사후 기록한다.
- 나중에 모델 라우팅이 필요해지면 `RouteDecision {intent, tool_hint, model, reason}` 경계에 classifier/router를 붙인다.
- 정확한 제목/초안 같은 구조적 신호만 가벼운 shortcut으로 허용한다.

## Considered Options

- **규칙 pre-classifier**: 흔한 유형은 결정적이지만 표현 목록이 brittle하다.
- **LLM classifier call**: 명시적 라벨은 얻지만 지금은 추가 호출 이득이 작다.
- **고정 pipeline**: 예측 가능하지만 Agent의 적응성이 사라진다.
- **LLM-only + UI/API intent**: 채택. 추가 호출 없이 유연성과 구조적 신호를 함께 쓴다.

## Consequences

- 요청 유형 자동 분류 정확도는 LLM tool 선택과 UI intent에 의존한다.
- `auto` 요청의 유형은 사후 기록이므로, 유형별 평가는 tool 호출 로그와 함께 봐야 한다.
- classifier/router를 추가할 때 Agent loop를 바꾸지 않아도 되는 seam을 남긴다.
- 모델이 여러 개가 되면 **모델 라우팅 classifier/router는 별도로 필요**하다. 선택된 모델이 tool을 고르는 구조라면 tool selector도 그대로 필요하다.
- classifier가 tool/workflow까지 정하면 LLM selector는 필요 없어질 수 있지만, 그건 Agent가 아니라 고정 pipeline에 가깝다.
- 날짜/리포트/초안 단어 목록은 만들지 않는다.
