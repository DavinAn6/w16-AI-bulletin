# 검색 순위도 Dense 하나로 맞춘다

- 상태: 확정
- 날짜: 2026-12-12
- 관련: [설계](../design.md), [ADR-0009 대체](0009-hybrid-search.md)

## Context

- [ADR-0009](0009-hybrid-search.md)는 Dense+BM25+RRF로 "시간"만 겹치는 오탐을 밀어내려 했다.
- 이후 답변 근거 판정은 **Dense 최고 점수**(0.55)와 LLM direct/case 분류로 바뀌었다.
- 그런데 검색 순위는 RRF, 임계값은 Dense라서 기준이 달랐다. 표시되는 related도 RRF 순서인데 점수는 Dense라 순서와 점수가 어긋나 보였다.
- BM25를 related 표시의 필터로 쓰자는 제안도 검토했지만, BM25는 순위 가산점일 뿐 제외 조건이 아니었다.

## Decision

- 검색 순위를 **Dense 코사인 단일**로 바꾼다. BM25·RRF·토크나이저를 제거한다.
- 글 단위 대표 청크는 dense 최고 점수로 뽑고, top-k도 dense 내림차순으로 정렬한다.
- 임계값·`related`·`sources`가 모두 같은 Dense 점수를 쓴다.
- UI는 `sources`(답변 근거)와 `related`(참고 게시글)를 분리해 보여준다.

## Evidence

같은 23문항(`eval/questions.json`) 비교:

| 지표 | hybrid | dense-only |
|---|---|---|
| answerable hit@1 | 10/11 | 10/11 |
| answerable hit@3 | 11/11 | 11/11 |
| related hit@3 | 2/2 | 2/2 |
| unrelated 최고 점수 | 0.5289 | 0.5289 |
| avoid(오탐) | 1 | 1 |

top-3 구성은 일부 문항에서 달라졌지만, 측정한 지표에는 차이가 없었다.

## Considered Options

- **hybrid 유지**: 순위와 임계값의 기준이 다르고, 코드·테스트·문서가 늘어난다.
- **related만 BM25로 거르기**: 표시 문제는 풀리지만 이중 기준이 남는다. "오늘" 같은 우연 매칭도 걸러지지 않는다.
- **dense-only**: 채택.

## Consequences

- `rag/bm25.py`, RRF, 한국어 토크나이저가 사라진다. 테스트 6개를 제거하고 dense 순위 테스트 1개를 추가했다.
- 키워드 exact match 이점은 포기한다. 이 코퍼스·문항에서는 손실이 측정되지 않았다.
- eval 50문항+ 또는 키워드 질의 실패가 늘면 hybrid나 리랭커를 재검토한다 ([백로그](../backlog.md)).
- `related`가 Dense 점수 내림차순이라 표시 점수와 순서가 일치한다.
