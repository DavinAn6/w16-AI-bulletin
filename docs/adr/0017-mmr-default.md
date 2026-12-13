# 청크 선택 기본을 MMR로 둔다

- 상태: 확정
- 날짜: 2026-12-13
- 관련: [설계](../design.md), [ADR-0016](0016-chunk-packaging-default-single.md)

## Context

- [ADR-0016](0016-chunk-packaging-default-single.md)에서 single을 기본으로 두고 adaptive를 실험했다.
- 하지만 "좋은 글의 여러 청크"와 "다른 글의 다양성"을 동시에 다루기에는 adaptive의 margin/window가 거칠었다.
- MMR은 이미 선택한 청크와의 유사도를 벌점으로 줘서 **내용 중복**을 직접 줄인다.
- 청크 임베딩은 이미 L2 정규화되어 있어 추가 모델 없이 계산할 수 있다.

## Decision

- 기본값을 `RAG_PACKAGING=mmr`로 바꾼다.
- 후보는 `RAG_CANDIDATES=10` 청크, 선택은 `RAG_MMR_CHUNKS=3`, 예산 `RAG_BUDGET=2500`.
- `RAG_MMR_LAMBDA=0.7` (relevance 우선, 중복은 벌점).
- `single`과 `adaptive`는 비교/롤백용으로 유지한다.
- sources는 선택된 청크를 글 단위로 묶어 중복 제거한다.

## Evidence

answer eval 11문항, 각 정책 1회(MMR은 2회):

| 정책 | 키포인트 누락 | 평균 청크 | 평균 프롬프트 | 평균 응답 |
|---|---|---|---|---|
| single | 2 | 1.3 | 585자 | 16.1s |
| adaptive | 1 | 1.5 | 636자 | 37.1s |
| **MMR** | **1 (2회 모두)** | 1.8 | 591자 | 8.1~8.5s |

- 다중 청크 질문("문맥 교환 정의·비용·측정")은 single/adaptive **2/3**, MMR **3/3 (2회 모두)**.
- 남은 1건 누락은 실행마다 다른 질문에서 발생했다 (8B 비결정성).
- 프롬프트는 single과 비슷하고 adaptive보다 작다.

### 긴 글 검증 (11청크 × 2)

11청크 긴 글 2개를 추가하고 13문항으로 3청크와 5청크를 비교했다.

| 항목 | 3청크 (채택) | 5청크 |
|---|---|---|
| context recall (문맥 교환 / RAG) | 3/4, 2/4 | **4/4, 3/4** |
| 답변 키포인트 (문맥 교환 / RAG) | **2/4, 0~1/4** | 1/4, 0/4 |
| 평균 청크 | 2.0 | 2.9 |
| 평균 프롬프트 | 718자 | 980자 |

- 5청크는 context recall을 올렸지만 답변 커버리지는 오히려 떨어졌다.
- 8B가 긴 context에서 핵심을 놓치는 **생성 병목**이므로, 청크 수를 늘리는 대신 프롬프트/모델을 개선한다.
- 따라서 `RAG_MMR_CHUNKS=3`을 유지한다.

## Considered Options

- **single**: 단순하지만 좋은 글의 여러 청크를 버린다.
- **adaptive**: window가 긴 글의 필요한 청크를 놓쳤고, 프롬프트가 컸다.
- **per-post penalty**: 구현은 쉽지만 다른 글끼리의 내용 중복은 못 막는다.
- **MMR**: 채택.

## Consequences

- 후보 10개 × 선택 3개에서 pairwise cosine이 추가된다. 164청크 규모에서는 무시할 수준이다.
- `λ`는 11문항 eval로 정했다. long-post 13문항에서도 3청크가 답변 커버리지가 좋아 유지한다.
- 3 vs 5 비교는 로컬 qwen3:8b 기준이다. 운영 Gemini로 전환하면 13문항으로 다시 비교한다. 3은 8B의 context dilution을 피하는 현재 기본값이지, 모든 모델의 최적값은 아니다.
- MMR도 답변 생성 누락을 막지는 못한다. 생성 프롬프트/모델 개선은 별도다.
- reranker는 여전히 보류. MMR은 검색 순위 자체를 바꾸지 않는다.
