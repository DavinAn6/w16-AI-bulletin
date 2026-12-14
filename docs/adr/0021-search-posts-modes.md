# `search_posts`는 의미 검색과 조건 조회를 함께 맡는다

- 상태: 확정
- 날짜: 2026-12-14
- 관련: [설계](../design.md), [ADR-0013](0013-mcp-tool-registry.md)

## Context

- 과제의 `search_posts`는 “키워드·태그·기간으로 검색”을 요구한다.
- 기존 구현은 `query`가 필수라서 “어제 글만”, “rag 태그 글만”처럼 **검색어 없는 조건 조회**가 불가능했다.
- RAG의 Dense 검색은 의미 유사도 순위이고, 조건 조회는 SQL 필터·최신순이다. 둘은 같은 “검색”이 아니다.
- tool을 하나 더 두는 대신 `search_posts` 하나가 두 모드를 갖는 선택지가 있다.

## Decision

- `query`를 optional로 바꾼다.
- `query`가 있으면 기존 Dense 의미 검색을 한다.
- `query`가 없으면 `tag`·`days`·`keyword` 중 **최소 하나**를 요구하고, `repo.list_posts_filtered()`로 최신순 조회한다.
- browse 결과의 `score`는 `null`, `source_type`은 `post`다.
- 결과에 `created_at`·`tags`를 추가하고, 응답에 `mode: "search" | "browse"`를 넣는다.
- `detect_duplicate`는 기존처럼 `retriever.search()`를 쓴다. `search_posts`의 browse 모드와 무관하다.

## Considered Options

- **query 필수 유지**: 가장 단순하지만 기간·태그만으로 검색하는 요구를 만족하지 못한다.
- **`list_posts` tool 분리**: 역할은 깔끔하지만 tool이 8개가 되어 8B Agent의 선택 부담이 늘고, 과제가 `search_posts(tag=...)`를 기대하면 어긋난다.
- **`search_posts` 두 모드**: 채택. tool 수를 유지하고 과제의 `search_posts` 계약을 지킨다.

## Consequences

- `search_posts` 설명과 테스트가 두 모드를 다뤄야 한다.
- browse는 유사도 순위가 아니라 최신순이다.
- `days`는 “최근 N일(24시간×N)”이지 달력상 하루가 아니다. 달력 범위가 필요하면 `date_from`/`date_to`를 추가한다.
- browse에는 아직 `offset`이 없다. 결과가 `limit`을 넘으면 페이지네이션이 필요해진다.
- `query` 없이 아무 필터도 없으면 `INVALID_ARGUMENTS`로 거부한다.
