# HTTP tool/MCP는 localhost 전제로 두고 인증은 보류한다

- 상태: 확정
- 날짜: 2026-12-14
- 관련: [설계](../design.md), [ADR-0019](0019-mcp-adapter.md)

## Context

- `/api/tools`, `/api/tools/logs`, `/api/tools/<name>`, `/mcp`에는 인증이 없다.
- `/mcp`에는 Origin 검증, 세션, 인증이 없다.
- Flask의 `app.run(debug=True, port=5001)`은 기본적으로 `127.0.0.1`에 바인딩된다.
- 이 과제는 로컬 데모이고, 외부 MCP 클라이언트 연결은 필수가 아니다.
- 외부에 노출하면 누구나 tool을 실행하고 `get_post`로 글을 긁고 LLM tool을 반복 호출할 수 있다.

## Decision

- 현재는 **localhost 전제**로 둔다. 인증 코드는 넣지 않는다.
- `/api/tools*`, `/mcp`, `/api/agent/run`은 로컬 데모용이며, 외부 노출을 전제하지 않는다.
- 외부 MCP 클라이언트/원격 배포가 필요해지면 다음을 함께 적용한다.
  1. reverse proxy의 Basic Auth/SSO 또는 앱 인증
  2. HTTPS
  3. `TOOL_API_TOKEN` 기반 optional Bearer token (이번에는 보류)
  4. `debug=False`와 명시적 host 바인딩
  5. MCP Origin 검증/세션
- 토큰을 넣더라도 게시판 이용자 로그인과는 별개다. 게시판 접근 제한은 reverse proxy나 별도 로그인으로 다룬다.

## Considered Options

- **optional bearer token 지금 추가**: 로컬 데모에는 불필요하고, `/api/tools`를 브라우저 UI가 쓰므로 UI 토큰 문제가 생긴다. 보류.
- **full OAuth**: 과제 범위를 넘는다.
- **no auth + remote 허용**: 권장하지 않는다.
- **localhost only + 문서화**: 채택. 가장 단순하고 현재 위험과 일치한다.

## Consequences

- 외부 MCP 클라이언트는 기본 설정으로 접속할 수 없다. 필요하면 서버를 노출하고 인증을 추가해야 한다.
- 로컬 데모는 curl/브라우저에서 추가 헤더 없이 동작한다.
- 외부 노출 시 보안 작업이 남아 있다는 사실을 README/백로그에 명시한다.
- `debug=True`는 로컬 개발 전용이다. 배포 시 반드시 끈다.
