# MCP Tool은 in-process registry로 구현한다

- 상태: 확정
- 날짜: 2026-12-12
- 관련: [설계](../design.md), [ADR-0012](0012-dense-only-ranking.md)

## Context

- Day 4 요구사항: Tool 3개 이상, 입력 검증, 구조화된 에러, 호출 로그.
- Agent(Day 5)는 같은 Flask 프로세스 안에서 tool을 호출한다. 외부 MCP 클라이언트는 아직 없다.
- 선택지:
  - MCP SDK/전송 계층을 붙인 실제 MCP 서버
  - 프로세스 안 registry + MCP 스타일 스키마
  - 일반 함수 직접 호출

## Decision

- `tools/definitions.py`가 tool 스키마를, `tools/registry.py`가 검증·실행·로그를 맡는다.
- Tool 7개: `search_posts`, `get_post`, `detect_duplicate`, `suggest_title`, `suggest_tags`, `weekly_report`, `summarize_thread`.
- 정의는 MCP 스타일로 `name`, `description`, `inputSchema`를 노출한다.
  - `inputSchema`는 JSON Schema 부분집합: `type`, `properties`, `required`, `minLength`, `maxLength`, `minimum`, `maximum`, `default`, `additionalProperties`.
- 검증은 registry에서 직접 한다: 필수, 타입, 문자열 길이, 정수 범위, 알 수 없는 인자.
- 응답은 하나의 봉투로 통일한다.
  - 성공: `{ok: true, tool, result}`
  - 실패: `{ok: false, tool, error: {code, message, details}}`
- 에러 코드: `UNKNOWN_TOOL`, `INVALID_ARGUMENTS`, `POST_NOT_FOUND`, `LLM_BAD_OUTPUT`, `TOOL_FAILED`.
- 호출 로그는 `deque(maxlen=100)` + stdout JSON. `GET /api/tools/logs`로도 노출한다.
- HTTP façade: `GET /api/tools`, `POST /api/tools/<name>`, `GET /api/tools/logs`.
- Agent는 HTTP를 거치지 않고 `registry.run()`을 직접 호출한다.

## Considered Options

- **MCP SDK/전송 계층**: 단일 프로세스 과제에는 프로토콜·프로세스 관리 비용이 크다. 나중에 registry를 감싸면 된다.
- **일반 함수 직접 호출**: 스키마·에러·로그가 제각각이 된다.
- **DB 로그 테이블**: 재시작 후 보존되지만, 지금은 디버깅용 로그라 과하다.

## Consequences

- Tool 계층을 LLM 없이 테스트할 수 있다 (handler mock).
- 로그는 재시작하면 사라진다. 감사 로그가 필요해지면 DB/파일로 옮긴다.
- 실제 MCP 서버는 아니다. 외부 클라이언트가 필요해지면 registry를 MCP SDK에 연결한다.
- `suggest_title`·`suggest_tags`는 LLM 출력 품질에 의존한다. JSON이 깨지면 `LLM_BAD_OUTPUT`으로 실패한다.
- `detect_duplicate`의 0.80은 **경고** 기준이다. 자동 차단이 아니라 후보를 보여주고 Agent가 판단한다.
