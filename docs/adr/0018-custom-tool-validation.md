# Tool 입력 검증은 custom validator를 유지한다

- 상태: 확정
- 날짜: 2026-12-13
- 관련: [설계](../design.md), [ADR-0013](0013-mcp-tool-registry.md)

## Context

- Tool 7개의 인자는 모두 평면이다. 문자열·정수·boolean, required/default/enum/min/max 정도면 충분하다.
- `tools/definitions.py`의 `input_schema`는 JSON Schema 부분집합이고, `tools/registry.py`의 `validate_arguments()`가 직접 검증한다.
- 에러는 `INVALID_ARGUMENTS` + 한국어 메시지 + `{field, reason}` 구조다. Agent와 UI가 그대로 쓸 수 있다.
- 대안은 `jsonschema`(표준 JSON Schema 검증)와 Pydantic v2(모델 기반 검증 + 스키마 생성)이다.

## Decision

- 현재 custom validator를 유지한다.
- 스키마는 `tools/definitions.py` 한 곳에 두고, `list_tools()`가 그대로 `inputSchema`로 노출한다.
- 검증 범위: 객체, 알 수 없는 인자 거부, required, default, string(strip/min/max/enum), integer(boolean 제외/min/max), boolean.
- 에러는 `INVALID_ARGUMENTS` + `{field, reason}`를 유지한다.

## Considered Options

- **custom**: 채택. 의존성 0, 한국어 구조화 에러, 7개 평면 인자에 충분하다.
- **jsonschema**: 표준이지만 영어 에러를 한국어 `field/reason`으로 매핑해야 하고, default 적용·문자열 trim은 별도 정규화가 필요하다. 중첩 객체·배열·`format`이 필요해지면 재검토한다.
- **Pydantic**: 모델에서 `inputSchema`를 생성해 스키마 drift를 줄일 수 있지만, 모델·의존성·에러 매핑이 추가된다. 지금 규모에는 과하다.

## Consequences

- JSON Schema의 중첩 객체·배열·`oneOf`·`format`은 지원하지 않는다. 필요해지면 이 ADR을 갱신하고 `jsonschema` 또는 Pydantic으로 전환한다.
- 새 keyword를 추가하면 `_validate_value()`와 테스트를 함께 갱신해야 한다.
- 스키마와 검증기 사이의 drift 위험은 테스트로 관리한다. 현재 필수·미지 인자·타입·범위·enum·default 테스트가 있다.
- Tool 수가 늘거나 인자가 중첩되면 재검토한다.
