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
