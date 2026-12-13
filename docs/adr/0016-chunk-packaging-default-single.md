# 청크 패키징은 기본 single, adaptive는 실험 옵션으로 둔다

- 상태: 부분 대체 ([ADR-0017](0017-mmr-default.md))
- 날짜: 2026-12-13
- 관련: [설계](../design.md), [ADR-0008](0008-rag-answer-policy.md)

> 2026-12-13: MMR을 기본으로 바꿨다. single/adaptive는 비교·롤백용으로 유지한다.

## Context

- 긴 글(예: 5청크)에서 대표 청크 1개만 보내면 답변 커버리지가 부족할 수 있다.
- adaptive 정책을 구현했다.
  - 1위 글에 여러 청크가 있으면 대표 청크 ±1 window
  - 1위 글이 단일 청크면 글당 1청크로 다양성
  - `RAG_MARGIN`, `RAG_BUDGET`, `RAG_MAX_CHUNKS`로 조절
- answer eval 11문항으로 `single`과 `adaptive`를 비교했다.

## Evidence

| 항목 | single (기본) | adaptive |
|---|---|---|
| source/refusal/must_not fail | 0 | 0 |
| 키포인트 누락(1회) | 2건 | 1건 |
| 평균 청크 | 1.3 | 1.5 |
| 평균 프롬프트 | 585자 | 636자 |
| 평균 응답 시간(1회) | 16.1s | 37.1s |

- adaptive가 키포인트 누락을 1건 줄였지만, 8B 출력 비결정성 범위 안이다.
- "문맥 교환 정의·비용·측정" 질문은 adaptive도 2/3이었다.
  - 3청크 window가 5청크 글의 측정 청크까지 포함하지 못했다.
- 프롬프트와 지연은 adaptive가 더 크다.

## Decision

- 기본값은 `RAG_PACKAGING=single` (글당 대표 청크 1개).
- adaptive는 `RAG_PACKAGING=adaptive`로 켜는 실험 옵션으로 유지한다.
- Day 5 intent routing에서 설명형 질문에만 adaptive를 쓰는 방향을 재검토한다.

## Considered Options

- **adaptive 기본**: 현재 eval에서 뚜렷한 품질 이득이 없고 비용이 늘어난다.
- **top-post-first**: 1위 글에 무조건 집중. 목록/비교형 질문에 불리할 수 있다.
- **MMR**: 원리적이지만 λ 튜닝과 추가 계산이 필요하다.
- **single 유지 + adaptive opt-in**: 채택.

## Consequences

- 현재 기본 동작은 기존과 같다.
- 긴 글 커버리지는 intent routing과 더 어려운 long-post eval 이후 개선한다.
- `RAG_MAX_CHUNKS`를 늘리면 커버리지는 오르지만 프롬프트가 커진다.
- window가 5청크 글 전체를 보장하지 않는다는 한계가 확인됐다.
