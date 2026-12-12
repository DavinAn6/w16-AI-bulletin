# RAG 답변은 글 단위 top-k와 3단계 근거 판정을 거친다

- 상태: 확정
- 날짜: 2026-12-12
- 관련: [설계](../design.md)

## Context

- 청크가 겹치고 한 글에 여러 청크가 있어, top-k 청크를 그대로 쓰면 한 글이 컨텍스트를 독식한다.
- 초기 임계값 0.35는 도메인 밖 질문(0.454)을 거르지 못했다.
- **관련 경험은 있지만 질문에 직접 답하지 않는 경우**를 "답"으로 처리하면 오해를 부른다. 예: "O(n log n) 알고리즘 알려줘"에 Quick Sort 언급만 있는 글.
- 모델이 근거 없다고 답했는데 출처를 붙이면 사용자를 오도한다.

## Decision

1. 청크를 글 단위로 묶어 대표 청크 1개씩, 상위 `TOP_K`(3) 글을 쓴다.
2. 최고 유사도가 `MIN_SIMILARITY`(0.55) 미만이면 LLM을 부르지 않고 근거 부족 응답을 반환한다.
3. LLM은 `{"status": "answer" | "partial" | "none", "used_refs": [...], "answer": "..."}` JSON으로 응답한다.
   - `answer`: 참고만으로 질문에 **완전히** 답한다.
   - `partial`: 관련은 있지만 직접 답은 아니다. answer는 "게시판에는 직접 답이 없습니다"로 시작하고 관련 내용만 요약한다.
   - `none`: 참고가 질문과 무관하다.
4. `none`이거나 `used_refs`가 비면 `mode=insufficient`, `sources=[]`.
5. 응답은 `{answer, sources, mode, related, max_score}`. `related`는 임계값을 넘은 검색 상위 글을 항상 담는다.

## Considered Options

- **2분류(answer/unanswerable)**: 단순하지만 관련 글을 버린다.
- **임계값만 사용**: 0.454 같은 경계 사례를 놓친다.
- **LLM 자유 텍스트 + 문구 매칭**: 표현이 바뀌면 깨진다.

## Consequences

- 답을 못 해도 `related`로 관련 글을 보여준다. 사용자는 게시판에 무엇이 있는지 알 수 있다.
- `partial` 답변은 "게시판에는 직접 답이 없습니다"로 시작하도록 프롬프트에 명시한다.
- 인용을 빠뜨린 정상 답변도 `insufficient`로 처리될 수 있다 (보수적).
- 22문항 평가(답 10, 관련 2, 무관 10)에서 0.55가 false refusal 0, false answer 0이었다. 문항이 적어 과적합 위험이 있다.
