# Post와 Comment는 수정·삭제하지 않는다

Post와 Comment는 한 번 저장되면 수정하거나 삭제하지 않으며, 이 기능은 과제 전체 범위에서 제외한다. 게시판 데이터는 이후 RAG 문서(chunk와 embedding)의 원본이 되는데, 수정·삭제를 허용하면 원본이 바뀔 때마다 해당 chunk와 embedding을 갱신하거나 지우는 동기화 로직이 필요하다. 데이터가 추가만 된다는 전제를 두면 RAG 인덱스는 "새 글이 생기면 추가한다"만 고려하면 되므로, 학습 목표인 RAG·MCP·Agent 구현에 집중할 수 있다.

## Consequences

- 이 결정을 뒤집어 수정·삭제를 추가하면 RAG 인덱스 갱신 정책도 함께 설계해야 한다.
- 잘못 입력된 Seed data는 원본 JSON을 고친 뒤 Seed script로 DB 전체를 다시 적재해서 바로잡는다.
