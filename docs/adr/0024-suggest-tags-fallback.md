# `suggest_tags`는 LLM 실패 시 기존 태그로 fallback한다

- 상태: 확정
- 날짜: 2026-12-14
- 관련: [설계](../design.md), [ADR-0015](0015-ai-tags-derived.md)

## Context

- `suggest_tags`는 LLM이 JSON 태그를 제안하고, `normalize_tags`로 정리해 최대 5개를 반환한다.
- LLM이 JSON을 깨거나 빈 배열을 반환하면 `LLM_BAD_OUTPUT`으로 tool 전체가 실패한다.
- 글 저장 후 `autotag.generate()`가 `registry.run("suggest_tags")`를 호출하므로, 이 실패는 AI 태그가 비는 결과로 이어진다.
- 로컬 8B는 태그를 지어내거나 형식을 어길 수 있고, LLM 호출은 1~2초가 걸린다.

## Decision

- LLM을 먼저 호출한다.
- LLM 호출 예외, JSON 파싱 실패, 빈 결과면 **기존 작성자 태그** 중 제목·본문에 등장하는 것을 빈도순으로 fallback한다.
- 응답에 `source: "llm" | "fallback"`을 넣는다.
- `autotag.generate()`는 기존처럼 `suggest_tags`를 호출하므로 fallback 로직을 자동으로 재사용한다.
- fallback은 영문 태그에 단어 경계를 적용하고, 한글 태그는 substring으로 매칭한다.

## Considered Options

- **LLM only**: 가장 단순하지만 JSON 실패 시 AI 태그가 빈다.
- **deterministic only**: 빠르고 안정적이지만 새 태그를 만들지 못한다.
- **LLM + validation + fallback**: 환각을 줄일 수 있지만 검증 규칙과 테스트가 늘어난다. 지금은 보류.
- **LLM + fallback**: 채택. AI의 새 태그 생성과 결정적 안전망을 모두 얻는다.

## Consequences

- LLM이 실패해도 빈 태그 대신 기존 태그 후보를 얻는다.
- fallback은 **문자 그대로 등장하는 기존 태그**만 잡는다. `임베딩`과 `embedding`처럼 언어가 다른 동의어는 LLM 경로에서만 잡힌다.
- fallback 결과는 기존 태그 어휘를 강화하므로 새 태그 다양성은 LLM 경로에 의존한다.
- `source`로 LLM/fallback 여부를 구분할 수 있다.
- 글 저장은 여전히 태그 생성 실패와 무관하게 성공한다.
