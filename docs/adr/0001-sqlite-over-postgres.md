# SQLite를 쓰고 벡터 검색은 파이썬에서 한다

- 상태: 확정
- 날짜: 2026-12-12
- 관련: [설계](../design.md)

## Context

- 글 34개, 댓글 45개, 청크 87개 규모다.
- 과제의 학습 목표는 DB가 아니라 RAG·MCP·Agent다.
- seed를 다시 만들 수 있어야 하고, 제출자가 바로 실행할 수 있어야 한다.
- 서버 설치 없이 파일 하나로 끝나는 것이 반복 실험에 유리하다.

## Decision

SQLite를 쓰고, 모든 SQL은 `repo.py`에만 둔다. 임베딩은 `chunks.embedding`에 JSON 문자열로 저장하고, 유사도는 파이썬에서 코사인으로 계산한다. 별도 벡터 DB는 쓰지 않는다.

## Considered Options

- **PostgreSQL + pgvector**: 벡터 인덱스가 있지만 서버·Docker·계정 관리가 추가된다. 87개에서는 인덱스 이득이 0이다.
- **MongoDB Atlas**: 클라우드 의존이 생기고, 게시판 데이터는 관계형이다.
- **MySQL/MariaDB**: 서버 비용은 Postgres와 같은데 벡터 생태계가 더 작다.

## Consequences

- 동시 쓰기와 네트워크 접속은 지원되지 않는다. 단일 프로세스 Flask에는 문제없다.
- WAL 모드와 `busy_timeout` 10초를 켰다. 읽기와 쓰기가 서로를 덜 막지만, 쓰기는 여전히 한 번에 하나다.
- 동시 요청 테스트(8 writer + 8 reader)에서 에러 0을 확인했다 (2026-12-12).
- SQLite FTS5의 기본 토크나이저는 한국어 형태소를 나누지 못한다. 키워드 검색은 `LIKE`로 시작한다.
- 규모가 커지면 `repo.py`와 `retriever.py`만 교체해 pgvector로 옮긴다. seed 재생성으로 데이터 이전은 불필요하다.
