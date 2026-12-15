# 청킹 전략 실험 결과 현재 문장 경계 청킹을 유지한다

- 상태: 확정
- 날짜: 2026-12-15
- 관련: [설계](../design.md), [ADR-0007](0007-chunking-paragraph-sentence.md), [검증 기록](../verification.md)

## Context

- 지금까지 운영 청커는 문단·문장 경계를 우선하는 `rag/chunker.py` 하나였다.
- 긴 글은 54개 seed 중 2개뿐이라 fixed/semantic/hierarchical 차이를 비교하기에 표본이 작았다.
- 청킹은 검색 품질과 프롬프트 크기, 인덱싱 비용에 동시에 영향을 준다.
- “Default/Fixed, Recursive, Semantic, Parent-child” 전략을 같은 조건에서 비교할 필요가 있었다.

## Decision

- 긴 다주제 글 3개를 seed에 추가해 57개 글, 195청크로 실험했다.
- 같은 seed, 같은 `bge-m3` 임베딩, 같은 검색·패키징으로 청커만 바꿔 비교했다.
  - 평가: 기존 검색 42문항 + 긴 글 구간 질문 20문항(정답 문구가 top chunk/context에 있는지)
- **운영 기본은 현재 문장 경계 청킹(`chunk_text`, target 500/max 700/overlap 1문장)을 유지한다.**
- `rag/chunkers.py`와 `scripts/eval_chunking.py`는 실험용으로 남긴다. 운영 인덱서는 바꾸지 않는다.

## 실험 결과 (2026-12-15)

| 전략 | 청크 수 | 평균/최대 | 문장 끝 비율 | 인덱싱 ms | 기존 hit@3 | 긴 글 chunk@1 | 긴 글 chunk@3 | 긴 글 context@3 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| fixed 500/100 | 198 | 298/500 | 68% | 9,405 | 28/28 | 15/20 | 19/20 | 19/20 |
| sentence 500/700/1 (현재) | 195 | 282/500 | 100% | 8,894 | 28/28 | 14/20 | **20/20** | **20/20** |
| semantic 0.50 | 164 | 328/700 | 100% | 24,190 | 28/28 | 15/20 | 18/20 | 18/20 |
| semantic 0.60 | 213 | 265/700 | 100% | 25,018 | 28/28 | 12/20 | 17/20 | 17/20 |
| hierarchical parent1500/child300 | 289 | 205/300 | 100% | 10,782 | 28/28 | **18/20** | **20/20** | **20/20** |

- 기존 42문항 post-level hit@3는 모든 전략 28/28, unrelated false answer 0/12로 동일했다.
- Fixed는 문장 중간 절단이 32% 발생했고, 긴 글 1문항(#20)을 top-3에서 놓쳤다.
- Semantic은 이 코퍼스/구현에서 긴 글 검색이 오히려 나빴고, 문장 임베딩 때문에 인덱싱이 약 2.7배 느렸다.
- Hierarchical은 긴 글 chunk@1이 18/20으로 가장 좋았지만 chunk@3/context@3는 현재와 같았고,
  청크 수가 48% 많고 인덱싱이 21% 느리며 parent 저장·확장 로직이 추가로 필요하다.
- 현재 문장 청킹은 긴 글 chunk@3/context@3 20/20, 문장 끝 비율 100%, 가장 빠른 인덱싱을 보였다.

## Considered Options

- **Fixed-size**: 구현은 단순하지만 문장 중간 절단과 검색 손실이 확인됐다.
- **Semantic**: 문장 임베딩 비용이 크고, 단순 centroid threshold 방식은 이 데이터에서 개선이 없었다.
- **Hierarchical**: chunk@1은 좋지만 저장·패키징 복잡도와 비용이 늘고, 현재 지표에서는 chunk@3/context 이득이 없었다.
- **현재 문장 경계 청킹**: 채택. 품질·비용·단순성 균형이 가장 좋다.

## Consequences

- 운영 청커와 기존 ADR-0007 결정은 유지한다.
- 청킹 전략을 바꾸려면 `scripts/eval_chunking.py`로 같은 지표를 다시 비교한다.
- Hierarchical은 긴 글 비중이 늘거나 context 부족이 반복될 때 다시 검토한다. 이때 parent 확장을 패키징에 넣고 답변 키포인트 eval까지 확인한다.
- Semantic은 더 나은 경계 알고리즘(percentile breakpoint 등)이나 문서 구조가 뚜렷한 데이터가 생기면 재평가한다.
- 이 실험은 검색/구간 포함 지표 중심이며 LLM 답변 키포인트 eval은 별도로 필요하다.
