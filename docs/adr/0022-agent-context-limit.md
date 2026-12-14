# Agent context 제한은 tool이 아니라 harness 경계에 둔다

- 상태: 확정
- 날짜: 2026-12-14
- 관련: [설계](../design.md), [ADR-0021](0021-search-posts-modes.md)

## Context

- `get_post`는 본문과 모든 댓글을 반환한다. 긴 글은 3,700자, 댓글도 여러 개다.
- Agent가 `get_post`를 반복하면 LLM messages가 빠르게 커지고, 8B는 긴 context에서 핵심을 놓칠 수 있다.
- `include_comments`/`max_body_chars`를 LLM이 “필요할 때” 고르게 하는 방식은 8B에서 불안정하다. LLM은 tool 인자를 스스로 판단하지만, 그 판단을 테스트로 보장하기 어렵다.
- tool/API/MCP는 전체 데이터를 반환해야 하고, LLM에 들어가는 context만 제한하는 편이 역할이 명확하다.

## Decision

- `get_post`는 계속 full 본문+댓글을 반환한다. tool 입력에 `include_comments`/`max_body_chars`를 넣지 않는다.
- `agent/context.py`가 Agent harness의 길이 제한을 맡는다.
  - `limit_tool_result(name, result, max_chars)`가 LLM messages에 넣기 전에 결과를 제한한다.
  - `GET_POST`는 body를 문장 경계에서 자르고, comments는 예산 안에서 유지한다.
  - 결과에 `truncated`, `original_chars`, `body_truncated`, `comments_truncated` 메타를 붙인다.
- 기본 한도는 `AGENT_TOOL_MAX_CHARS=8000`이다.
- 전체 messages 예산(`AGENT_CONTEXT_MAX_CHARS`)은 Agent 루프가 생기는 Day 5에서 이 모듈에 추가한다.

## Considered Options

- **tool에서 자르기**: API/MCP/UI도 잘린 데이터만 받는다. 기각.
- **LLM에 옵션 제공**: 8B 판단에 의존하고 테스트가 어렵다. 기각.
- **body만 기본 반환**: 댓글에 있는 답을 놓칠 수 있다. 보류.
- **harness 모듈**: 채택. tool은 full, LLM context만 제한한다.

## Consequences

- API/MCP/UI는 full 데이터를 유지한다.
- Agent loop는 `limit_tool_result()`를 호출해야 한다. 호출을 빠뜨리면 context 제한이 적용되지 않는다.
- 잘린 결과를 받은 LLM은 `truncated`를 보고 `summarize_thread` 같은 다른 tool을 선택할 수 있다.
- 전체 messages 예산과 오래된 tool 결과 제거는 Day 5 Agent 루프에서 추가한다.
- 글자 수 제한은 토큰 제한의 근사치다. 정확한 토큰 계산이 필요해지면 tokenizer를 붙인다.
