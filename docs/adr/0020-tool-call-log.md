# Tool 호출 로그는 redacted JSONL로 남긴다

- 상태: 확정
- 날짜: 2026-12-14
- 관련: [설계](../design.md), [ADR-0013](0013-mcp-tool-registry.md)

## Context

- 기존 로그는 `deque(maxlen=100)`과 stdout뿐이라 재시작하면 사라지고, 100건까지만 남는다.
- Agent가 한 번 실행될 때 여러 tool을 호출하므로 `trace_id`/`step`으로 묶을 수 있어야 한다.
- `get_post`·`suggest_title`·`suggest_tags`의 arguments에는 글 제목·본문이 들어간다. 원문을 그대로 파일에 남기면 민감정보가 디스크에 영구 저장된다.
- Day 5 Agent 로그를 위해 tool 호출을 실행 단위로 조회할 수 있어야 한다.

## Decision

- 메모리 `deque(100)`과 stdout은 **즉시 조회/실시간 로그**로 유지한다.
- `logs/tool_calls.jsonl`에 한 줄씩 append한다.
- `trace_id`와 `step`을 로그 필드에 추가한다.
- arguments는 **redaction**한다.
  - `post_id`, `scope`, `days`, `limit`, `include_ai_tags`, `tag`만 값 유지
  - `query`, `keyword`, `title`, `body` 등은 `_len`·`_hash`만 기록
  - `LOG_VERBOSE=1`이면 preview 30자 허용 (로컬 디버깅 전용)
- 결과는 본문 대신 `result_keys`와 `result_count`만 기록한다.
- rotation은 `LOG_MAX_BYTES`(기본 5MB) · `LOG_BACKUP_COUNT`(기본 3)로 한다.
- `LOG_PATH=""`이면 파일 로그를 끈다. 테스트는 기본으로 끈다.

## Considered Options

- **memory만 유지**: 가장 단순하지만 재시작 시 소실되고 `trace_id`가 없다.
- **JSONL 원문 저장**: 구현은 쉽지만 본문·질문이 디스크에 남는다. 기각.
- **SQLite `tool_calls`**: 조회·통계에 강하지만 스키마·마이그레이션·쓰기 비용이 추가된다. 감사/통계가 필요해지면 재검토.
- **redacted JSONL**: 채택. 영속성과 단순함을 얻고 원문 저장을 피한다.

## Consequences

- 로그는 재시작 후에도 파일에 남지만, `GET /api/tools/logs`는 메모리 최근 100건만 본다.
- 파일 로그는 단일 프로세스 기준이다. 여러 워커/프로세스에서는 중앙 로그 수집기나 별도 writer가 필요하다.
- 해시는 암호화가 아니다. 원문을 남기지 않는 것이 우선이며, `LOG_VERBOSE`는 로컬에서만 쓴다.
- rotation은 디스크 증가를 막지만 감사 등급의 보존·불변성은 아니다. 필요하면 DB/전용 로그 저장소로 옮긴다.
