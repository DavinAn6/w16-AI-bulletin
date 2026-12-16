# 중복 판정은 duplicate/similar/none 3단계로 둔다

- 상태: 부분 대체 ([ADR-0042](0042-duplicate-threshold-075.md))
- 날짜: 2026-12-14
- 관련: [설계](../design.md), [ADR-0013](0013-mcp-tool-registry.md)

> 2026-12-16: 60쌍 eval 확장 후 duplicate threshold를 0.80에서 0.75로 조정했다(ADR-0042). similar 0.70과 3단계 구조는 유지한다.

## Context

- 기존 `detect_duplicate`는 `max_score >= 0.80`이면 `is_duplicate=true`인 단일 boolean이었다.
- 45쌍(duplicate/similar/none 각 15) eval 결과 duplicate와 similar 점수가 0.769~0.815에서 겹쳤다.
- 단일 threshold로는 “같은 글”과 “같은 주제”를 완전히 분리할 수 없었다.
- 제목 exact match는 이 데이터에서 거의 도움이 되지 않았다. duplicate 15쌍의 제목이 모두 달랐다.
- 사용자는 duplicate든 similar든 **해당 글을 보여주는 것**이 유용하다고 판단했다.

## Decision

- `detect_duplicate`는 `level`을 반환한다.
  - `duplicate`: `max_score >= DUPLICATE_THRESHOLD` (기본 0.80)
  - `similar`: `SIMILAR_THRESHOLD <= max_score < DUPLICATE_THRESHOLD` (기본 0.70)
  - `none`: `max_score < SIMILAR_THRESHOLD`
- `is_duplicate`는 backward compatibility로 유지한다. `level == "duplicate"`일 때만 true다.
- `candidates`는 level과 무관하게 **항상 반환**한다. UI/Agent는 duplicate/similar일 때 후보를 보여주고, none이면 숨길 수 있다.
- `threshold`(duplicate)와 `similar_threshold`를 함께 반환한다.
- 제목 정규화는 중복 판정의 주 신호로 쓰지 않는다.

## Evidence

`eval/duplicate_pairs.json` 45쌍, bge-m3 임베딩 기준:

| label | min | median | max |
|---|---|---|---|
| duplicate | 0.7694 | 0.8307 | 0.9159 |
| similar | 0.6144 | 0.7234 | 0.8153 |
| none | 0.4137 | 0.4445 | 0.5134 |

- threshold 0.80: precision 0.923, recall 0.800, similar FP 1, none FP 0
- threshold 0.70: similar 15개 중 10개를 similar로 잡고, none FP 0
- 0.80에서 duplicate 3개(0.7694, 0.7933, 0.7994)는 similar로 남는다. 사라지지 않는다.

## Considered Options

- **단일 0.78**: precision/recall 0.933으로 균형이 좋지만, duplicate와 similar를 구분해 보여줄 수 없다.
- **단일 0.75**: duplicate 15/15를 잡지만 similar 2개가 duplicate가 된다.
- **단일 0.82**: similar/none 오탐 0이지만 duplicate 6개를 놓친다.
- **제목 exact match 추가**: 이 데이터에서는 영향이 거의 없다. 기각.
- **LLM judge**: 경계 사례를 더 잘 나눌 수 있지만 비용·비결정성이 추가된다. 보류.
- **3단계**: 채택.

## Consequences

- duplicate 3개는 `similar`로 표시된다. 사용자는 여전히 해당 글을 볼 수 있다.
- similar 1개(0.8153)는 duplicate로 표시될 수 있다. 라벨이 45쌍뿐이라 경계는 재조정 여지가 있다.
- UI/Agent는 `level`을 기준으로 표시를 결정한다. `candidates`는 항상 있으므로 표시 정책만 정하면 된다.
- 표본이 작으므로 라벨이 늘면 threshold를 다시 측정한다.
