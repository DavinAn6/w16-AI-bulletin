# 제목이 명시된 글 요약은 generic RAG보다 먼저 처리한다

- 상태: 확정
- 날짜: 2026-12-12
- 관련: [설계](../design.md), [ADR-0008](0008-rag-answer-policy.md)

## Context

- "프로젝트 회고: 협업 방식 개선 전략 이라는 게시글 댓글 내용 정리해줘" 질문에서
  - Dense 검색 1위는 타깃 글이었다 (0.6954).
  - 그러나 2콜 grading이 타깃 글을 direct에서 빼고, 다른 글("리뷰 미팅...")의 댓글만 direct로 남겼다.
  - 답변은 다른 글의 댓글을 요약했고, `sources`도 다른 글이었다.
- generic RAG는 "특정 글의 본문/댓글"을 해석하는 기능이 아니라, 질문과 가까운 청크를 찾아 답하는 흐름이다.
- 댓글은 별도 청크라서 타깃 글의 댓글이 top-k에 항상 들어온다는 보장도 없다.
- 댓글 요약뿐 아니라 **본문 요약, 본문+댓글 요약**도 같은 문제를 겪는다.

## Decision

- generic RAG 전에 **글 제목 + 요약 의도**를 감지한다.
  - 질문에 기존 글 제목이 포함되고, `요약`/`정리`/`흐름`/`내용`/`반응` 중 하나가 있으면 해당 경로로 보낸다.
- 범위는 질문의 단어로 정한다.
  - `댓글`/`코멘트` + `본문` → `all`
  - `댓글`/`코멘트`만 → `comments`
  - `본문`/`글 내용`/`본문 요약` → `post`
  - 범위 단어가 없으면 → `all`
- 해당 글의 요청 범위만 LLM에 넣어 요약하고, `sources`를 그 글로 고정한다.
- `comments` 범위에서 댓글이 없으면 LLM 호출 없이 "이 글에는 댓글이 없습니다."를 반환한다.
- 구현: `rag/summary.py`, `answer.answer_question()`의 첫 단계.
- 같은 함수를 `summarize_thread(post_id, scope)` tool이 재사용한다.

## Considered Options

- **grading 프롬프트만 수정**: 타깃 글을 direct로 살릴 수는 있지만, 타깃 댓글이 top-k에 없으면 여전히 틀린다.
- **Agent + `summarize_thread` tool만 사용**: 구조적으로 맞지만 현재 assistant 화면은 Agent가 아니라 RAG를 호출한다.
- **전용 `/api/posts/<id>/summary` 엔드포인트**: 글 화면에는 맞지만, 채팅형 질문은 해결하지 못한다.
- **제목 매칭 + 범위별 요약 shortcut**: 채택. 현재 화면에서 바로 동작하고, tool/Agent가 같은 함수를 재사용한다.

## Consequences

- 제목이 정확히(구두점 무시) 포함된 질문은 안정적으로 타깃 글을 찾는다.
- 제목을 생략한 "이 글 요약해줘"는 여전히 generic RAG로 가며, 글 화면 context가 필요하다.
- 이후 "검색 → 후보 선택/되묻기 → summarize_thread" 경로는 [백로그](../backlog.md)와 [Day 5 설계 메모](../plans/day5-agent-design.md)에 기록했다. 아직 구현 전이다.
- `sources`의 score는 0.0으로 둔다. 검색 점수가 아니라 "제목으로 고정한 출처"이기 때문이다.
