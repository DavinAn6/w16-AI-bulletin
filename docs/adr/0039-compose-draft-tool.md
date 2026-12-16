# write 화면 AI 초안은 compose_draft tool을 직접 호출하고 저장은 분리한다

- 상태: 확정
- 날짜: 2026-12-16
- 관련: [설계](../design.md), [함수 흐름](../function_flow.md), [ADR-0036](0036-day5-write-check.md)

## Context

- 글쓰기 화면에는 “AI로 점검”만 있고, 빈 화면에서 글을 시작할 때 쓸 **초안 생성** 기능이 없었다.
- 초안은 게시판의 관련 글을 참고해야 하므로 `search_posts`, `get_post`, `suggest_tags`가 필요하다.
- 초안 생성은 저장·발행과 분리되어야 한다. 사용자가 확인·수정한 뒤 기존 `POST /api/posts`로 저장해야 한다.
- write 화면은 이미 “AI로 점검”에서 `/api/agent/run`을 쓰고 있지만, 초안 생성은 단일 tool 호출로 충분하다.
- `compose_draft`를 registry에 넣으면 MCP와 Agent에서도 같은 tool을 재사용할 수 있다.

## Decision

- `compose_draft` tool을 `WRITING_TOOLS`에 추가한다.
  - 입력: `topic`(필수, 1~200자), `title`(선택 힌트, 기본 ""), `body`(선택 힌트, 기본 "")
  - 출력: `{title, body, tags}`만 반환한다. 저장·발행하지 않는다.
  - 처리 순서:
    1. `search_posts(query=topic, limit=3)`
    2. top 결과를 `get_post(post_id)`로 읽어 본문 참고 (실패하면 검색 snippet 사용)
    3. 주제·현재 힌트·참고 글로 LLM에 제목/본문 JSON을 요청
    4. `suggest_tags(title, body, limit=5)`로 태그를 붙임
- write 화면에 **“AI 초안 채우기”** 버튼을 추가하고 `POST /api/tools/compose_draft`를 직접 호출한다.
  - 현재 제목 또는 본문을 `topic`으로 보내고, 현재 제목/본문은 힌트로 함께 보낸다.
  - 둘 다 비어 있으면 먼저 입력하라고 안내한다.
  - 응답의 title/body/tags를 입력칸에 채우고, 저장은 기존 `POST /api/posts`가 담당한다.
  - `draftInFlight` guard로 중복 요청을 막는다.
- 새 `intent`/workflow는 만들지 않는다. `compose_draft`는 tool registry에 있으므로 MCP/Agent에서도 호출 가능하다.
- 관련 글이 없어도 주제와 힌트만으로 초안을 만들고, 참고 글이 없다는 사실을 프롬프트에 명시한다.

## Considered Options

- **Agent `intent=draft` workflow**: 공통 envelope·trace/run 로그는 남지만, RequestRouter/workflow/API 분기가 늘고 단일 tool 호출에는 과하다.
- **프론트에서 search/get/suggest를 각각 호출**: 네트워크 왕복과 orchestration이 분산되고 로그가 여러 번 생긴다.
- **direct tool endpoint**: 채택. 한 번의 tool 호출로 초안을 만들고, tool registry/MCP/Agent 재사용성을 유지한다.

## Consequences

- write 화면 “AI 초안 채우기”는 tool 호출 로그만 남고 Agent run 로그/trace_id는 남지 않는다. 이후 multi-step 초안이 필요하면 workflow로 감싼다.
- `compose_draft`는 LLM 2회(초안 JSON + suggest_tags)를 호출할 수 있다. `suggest_tags`는 실패 시 기존 태그 fallback을 사용한다.
- Agent auto가 `compose_draft`를 호출하면 검색 근거는 없지만 성공한 작업 결과로 `answer` 상태를 유지한다.
- 초안은 저장되지 않으므로 사용자가 확인·수정한 뒤 저장해야 한다.
