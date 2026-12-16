# MCP Tool은 생성형 LLM을 호출하지 않고, 생성과 판단은 Agent가 맡는다

MCP Tool은 DB 조회, Embedding 기반 유사 Post 검색, 기존 Tag 집계까지만 수행하고 Generation API를 호출하지 않는다. 요약, 개선 제목, 중복 여부 판단, 최종 Tag 선택처럼 글을 생성하거나 판단하는 일은 Day 5 Agent의 LLM이 Tool 결과를 받아 처리한다. Agent는 이미 Gemini로 요청을 판단하고 최종 답변을 생성하므로, Tool 안에서 다시 생성을 호출하면 한 번의 Agent 실행에서 Generation 호출 수와 지연, 429 위험이 늘고 Tool마다 Prompt, 출력 검증, 출력 오류 처리를 따로 갖춰야 한다.

이 결정은 이 프로젝트의 MCP Tool 책임 범위에 대한 것이다. MCP Tool 안에서 LLM을 호출하는 것은 일반적으로 가능하며, Day 3의 `rag.answer()`가 Generation API를 호출하는 구조도 바꾸지 않는다.

## Considered Options

- **생성 Tool 포함** (`summarize_thread`, LLM 기반 `suggest_tags`, `create_post_draft`): LMS 후보 이름의 의미를 그대로 따르고 Tool 하나로 완성된 결과를 얻는다. 대신 Tool마다 생성 오류 처리가 필요하고 Agent 실행 중 Generation 호출이 중첩된다.
- **혼합** (데이터 Tool + `summarize_thread`만 생성): 상세 화면 요약 버튼을 Tool에 바로 연결할 수 있지만 Tool의 책임 기준이 둘로 나뉜다.

## Consequences

- 구현하는 Tool은 `get_post`, `detect_duplicate`, `suggest_tags` 3개다. `detect_duplicate`는 중복 여부가 아니라 유사 Post 후보만 반환한다.
- `suggest_tags`는 유사 Post의 기존 Tag만 추천하므로 게시판에 없는 새 Tag는 Agent가 보완해야 한다.
- Tool만 호출해서는 완성된 요약이나 초안을 얻을 수 없다. 상세 화면 AI 요약 버튼도 Agent를 거치거나 Day 5에서 별도 경로를 정해야 한다.
- Generation 호출은 없어도 두 검색 Tool은 Embedding API에 의존하므로 외부 호출 실패를 처리해야 한다.
- Tool 안에서 생성이 필요해지면 이 결정을 다시 검토한다.
