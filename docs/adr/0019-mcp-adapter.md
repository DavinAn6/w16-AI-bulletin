# MCP 경계에는 JSON-RPC adapter를 둔다

- 상태: 확정
- 날짜: 2026-12-13
- 관련: [설계](../design.md), [ADR-0013](0013-mcp-tool-registry.md), [ADR-0018](0018-custom-tool-validation.md)

## Context

- [ADR-0013](0013-mcp-tool-registry.md)에서 Agent가 같은 프로세스의 `registry.run()`을 직접 호출하는 in-process 구조를 선택했다.
- Day 4 설계 리뷰 #6에서 응답 봉투를 MCP 표준에 맞추자는 요구가 나왔다.
- MCP는 `{content, isError}` 모양만이 아니라 **JSON-RPC 2.0 프로토콜**이다. `initialize`, `tools/list`, `tools/call`과 transport가 필요하다.
- core까지 MCP 봉투로 바꾸면 Agent가 `content` text를 다시 파싱해야 하고, `INVALID_ARGUMENTS` 같은 구조화 에러 코드가 `isError` boolean에 묻힌다.

## Decision

- core `registry.run()`은 `{ok, tool, result|error}`를 유지한다.
- `tools/mcp.py` adapter가 JSON-RPC 2.0 `initialize`, `tools/list`, `tools/call`을 처리한다.
- `POST /mcp`가 JSON-RPC over HTTP를 노출한다.
- `tools/call`의 성공·실행 오류는 MCP `CallToolResult`로 반환한다.
  - `content`: core 응답을 직렬화한 text
  - `structuredContent`: core 응답 그대로 (에러 코드 보존)
  - `isError`: core `ok`의 반전
- 알 수 없는 tool·인자는 JSON-RPC `-32602`, 알 수 없는 메서드는 `-32601`로 반환한다.
- notification은 `204 No Content`로 응답하지 않는다.

## Considered Options

- **core까지 MCP 봉투로 교체**: 실제 MCP 프로토콜이 아니고 Agent 파싱 비용이 늘어난다. 기각.
- **in-process만 유지**: 외부 MCP 클라이언트가 tool을 발견·호출할 수 없다. 보류.
- **MCP SDK + stdio/SSE 서버**: 완전한 transport와 세션을 얻지만 별도 프로세스·의존성·디버깅이 추가된다. 지금은 과하다.
- **JSON-RPC adapter**: 채택. core를 유지하면서 MCP 경계를 제공한다.

## Consequences

- Agent와 기존 `/api/tools`는 구조화 응답을 그대로 쓴다.
- MCP 클라이언트는 `POST /mcp`로 `tools/list`와 `tools/call`을 사용할 수 있다.
- 현재 transport는 HTTP JSON-RPC 하나다. Streamable HTTP/SSE, stdio, 세션, 인증은 범위 밖이다.
- `structuredContent`는 MCP의 optional field라 클라이언트가 무시해도 `content` text로 동작한다.
- 완전한 MCP SDK 클라이언트 호환이 필요해지면 transport를 보강하거나 SDK 서버를 추가한다.
- 이 결정은 transport 경계에 한정된다. stdio/Streamable HTTP로 바꿔도 `registry`·`handlers`·tool 스키마는 그대로다.
- 제품 데모는 Agent→`registry.run()`, MCP 데모는 `/mcp`에 테스트 클라이언트/curl로 확인한다. 외부 실제 클라이언트 연결은 과제 범위에서 선택이다.
