# duplicate threshold를 0.80에서 0.75로 조정한다

- 상태: 확정
- 날짜: 2026-12-16
- 관련: [설계](../design.md), [ADR-0023](0023-duplicate-levels.md), [검증 기록](../verification.md)

## Context

- ADR-0023은 45쌍 eval로 duplicate 0.80 / similar 0.70을 정했다.
- eval을 60쌍(duplicate 20 / similar 20 / none 20)으로 확장하면서 긴 다주제 글의 한 구간을 패러프레이즈한 duplicate 쌍 5개가 0.6925~0.7723으로 낮게 나왔다.
- 긴 글(본문 > 1,500자) duplicate는 0.80에서 0/5, short duplicate는 12/15가 잡혔다.
- 반면 none 최고점은 0.5134라 0.70 근처에서도 none 오탐은 없었다.
- 후보 top은 duplicate 20/20, similar 18/20에 올라 검색 자체보다 threshold 라벨이 문제였다.
- 글 길이별 동적 threshold(short 0.78 / long 0.74 등)도 계산했지만 최고 F1 0.842로 전역 0.75보다 낮고 복잡해 채택하지 않았다.

## Decision

- `DUPLICATE_THRESHOLD` 기본값을 **0.80 → 0.75**로 낮춘다.
- `SIMILAR_THRESHOLD` 기본값은 **0.70**을 유지한다.
  - `duplicate`: `max_score >= 0.75`
  - `similar`: `0.70 <= max_score < 0.75`
  - `none`: `max_score < 0.70`
- `config.py`와 `.env.example`의 기본값을 함께 바꾼다.
- `candidates`를 항상 반환하는 정책과 3단계 level 구조는 유지한다.

## Evidence (60쌍, bge-m3)

| threshold | precision | recall | F1 | similar FP | none FP |
|---|---:|---:|---:|---:|---:|
| 0.75 | 0.895 | 0.850 | **0.872** | 2 | 0 |
| 0.78 | 0.933 | 0.700 | 0.800 | 1 | 0 |
| 0.80 (이전) | 0.923 | 0.600 | 0.727 | 1 | 0 |
| 0.82 | 1.000 | 0.450 | 0.621 | 0 | 0 |

- 0.75에서 short duplicate 15/15, long duplicate 2/5를 잡는다(0.80은 short 12/15, long 0/5).
- similar 2쌍이 duplicate로 올라간다(0.8153은 0.80에서도 FP, 추가는 0.7652 1쌍).
- none 오탐은 0.75에서도 0건이다.

## Considered Options

- **0.80 유지**: precision 0.923으로 높지만 recall 0.600. 긴 글 구간 패러프레이즈를 duplicate로 거의 잡지 못한다.
- **0.78 절충**: recall 0.700, F1 0.800. 긴 글 개선이 작다.
- **글 길이별 동적 threshold**: short 0.78 / long 0.74도 F1 0.842로 0.75보다 낮고 구현·설명이 복잡하다.
- **0.75 / 0.70**: 채택. recall을 0.850까지 올리고 F1 0.872. similar 2쌍은 duplicate로 표시되지만 후보는 어느 쪽이든 보인다.

## Consequences

- duplicate 경고가 더 민감해진다. 같은 주제의 관련 글 일부가 `duplicate`로 표시될 수 있다.
- `similar` 구간이 0.70~0.75로 좁아진다. 0.70 미만은 none이다.
- `is_duplicate`는 `level == "duplicate"`일 때 true다.
- 긴 글 구간 쌍의 라벨 의미(전체 글 duplicate vs 일부 구간 중복)는 추후 사람이 재검토할 수 있다.
