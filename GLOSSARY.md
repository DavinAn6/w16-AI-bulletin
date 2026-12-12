# AI 게시판 도우미

크래프톤 정글 학습 게시판과, 그 게시판 데이터를 근거로 답하고 글쓰기를 돕는 AI 도우미.

## 게시판

**Post (게시글)**:
작성자가 제목, 본문, 태그를 붙여 올린 글. 한 번 저장되면 수정되거나 삭제되지 않는다.
_Avoid_: 글, article, thread

**Comment (댓글)**:
하나의 Post에 달린 짧은 글. Post와 마찬가지로 수정되거나 삭제되지 않는다.
_Avoid_: reply, 답글

**Author (작성자)**:
Post나 Comment를 쓸 때 입력하는 임의의 이름 문자열. 계정이 아니며, 같은 문자열이라도 같은 사람이라는 보장은 없다.
_Avoid_: user, member, 사용자 계정

**Tag (태그)**:
Post의 주제를 나타내는 짧은 키워드. 하나의 Post에 여러 개를 붙일 수 있으며, 항상 소문자로 표기한다(`RAG`와 `rag`는 같은 Tag `rag`).
_Avoid_: category, label

## RAG

**RAG Document**:
Post 하나의 제목, Tag, 본문, Comment를 검색용 텍스트로 합친 것. Post와 1:1로 대응한다.
_Avoid_: 문서, 게시글 문서

**Chunk**:
RAG Document를 검색에 알맞은 길이로 나눈 텍스트. 짧은 RAG Document는 나누지 않고 그 자체로 Chunk 하나가 된다. Embedding과 검색의 단위이며, 항상 하나의 Post에 속한다.
_Avoid_: 조각, segment

**RAG Index**:
모든 Chunk와 각 Chunk의 Embedding을 원본 Post와 연결해 모아 둔 것. 질문과 관련된 Chunk를 찾을 때 검색하는 대상이다.
_Avoid_: Vector DB
