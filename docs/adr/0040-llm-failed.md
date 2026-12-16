# LLM 제공자 오류는 LLM_FAILED로 분리하고 502로 반환한다

- 상태: 확정
- 날짜: 2026-12-16
- 관련: [설계](../design.md), [함수 흐름](../function_flow.md), [ADR-0024](0024-suggest-tags-fallback.md), [ADR-0037](0037-day5-agent-response.md)

## Context

- 기존 `registry.run()`은 handler에서 발생한 모든 예외를 `TOOL_FAILED`(HTTP 500)로 뭉뚱그렸다.
- LLM 연결/업스트림 장애와 tool 로직 버그가 같은 코드로 보여 Agent `tools_failed`·재시도 정책에서 구분할 수 없었다.
- `LLM_BAD_OUTPUT`은 LLM 호출 자체는 성공했지만 출력 형식이 틀린 경우라 연결 장애와 다르다.
- `suggest_tags`는 LLM 실패 시 기존 태그 fallback을 쓰는 의도된 동작이 있다 ([ADR-0024](0024-suggest-tags-fallback.md)).

## Decision

- `llm.py`에 `LLMError`를 두고, `embed`/`chat`/`chat_tools`의 provider 호출을 `_call`로 감싸 `openai.OpenAIError`를 `LLMError`로 변환한다.
  - 원문 provider 예외/스택은 응답에 노출하지 않는다.
- `registry.run()`은 `LLMError`를 `ToolError`/generic Exception과 분리해 `{code: "LLM_FAILED", message: "LLM 호출에 실패했습니다."}`로 반환한다.
  - 호출 로그의 `error` 코드도 `LLM_FAILED`로 남는다.
  - 그 밖의 예상 못한 예외는 기존대로 `TOOL_FAILED`(HTTP 500)다.
- HTTP 매핑:
  - `POST /api/tools/<name>`: `LLM_FAILED` → 502
  - `POST /api/agent/run`: AgentLoop가 오류 run을 기록한 뒤 re-raise한 `LLMError`를 잡아 `{status:"error", error:{code:"LLM_FAILED", message:...}}` → 502
- `LLM_BAD_OUTPUT`(출력 파싱/스키마 오류)은 별도 코드로 유지한다.
- `suggest_tags`의 LLM 실패 fallback은 그대로 둔다. fallback이 성공하면 tool은 성공이다.
- `/api/rag/ask`는 기존 string error + 502 계약을 유지한다 (이번 범위 밖).

## Considered Options

- **handler마다 try/except**: LLM 호출 위치마다 중복되고 새 handler에서 빠지기 쉽다.
- **모든 예외를 LLM_FAILED로**: tool 버그까지 LLM 장애로 오인한다.
- **LLMError 경계 + registry/API 매핑**: 채택. provider 오류를 한 곳에서 정규화하고 tool/Agent 경계에서 코드화한다.

## Consequences

- Agent `tools_failed`와 HTTP 응답에서 LLM 장애와 tool 로직 실패를 구분할 수 있다.
- `search_posts`의 embedding 실패, `suggest_title`/`summarize_thread`/`compose_draft`의 chat 실패는 `LLM_FAILED`로 일관되게 반환된다.
- OpenAI SDK 호출을 쓰지 않는 곳에서 발생한 임의 예외는 여전히 `TOOL_FAILED`다.
- `/api/rag/ask`는 아직 구조화된 `LLM_FAILED` 코드를 노출하지 않는다.
- 재시도/에스컬레이션 정책이 생기면 `LLM_FAILED`를 재시도 가능 신호로 쓸 수 있다.
