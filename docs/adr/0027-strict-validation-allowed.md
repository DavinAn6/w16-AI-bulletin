# Tool 검증은 strict를 유지하고 allowed 키를 안내한다

- 상태: 확정
- 날짜: 2026-12-14
- 관련: [설계](../design.md), [ADR-0018](0018-custom-tool-validation.md)

## Context

- 현재 custom validator는 모르는 인자를 `INVALID_ARGUMENTS`로 거부한다.
- 8B Agent가 `top_k`처럼 다른 이름을 보내거나 `_meta` 같은 부가 필드를 보내면 실패한다.
- 무시하면 Agent는 성공했다고 착각하지만, 의도한 인자가 적용되지 않을 수 있다.
- coerce(`"5"` → 5)와 alias(`top_k` → `limit`)는 재시도를 줄이지만, 조용한 변환과 tool별 예외 규칙을 만든다.

## Decision

- strict 검증을 유지한다. 모르는 인자는 계속 거부한다.
- 미지 인자 오류의 `details`에 `allowed` 키 목록을 넣는다.
- 타입 자동 변환과 alias는 넣지 않는다.
- Agent는 `allowed`를 보고 다음 호출에서 인자를 고친다.

## Considered Options

- **unknown 무시**: 루프는 덜 깨지지만 잘못된 호출을 숨긴다.
- **경고 후 무시**: 로그와 정책이 추가되고, 여전히 조용한 실패다.
- **coerce/alias**: 편하지만 예측이 어렵고 스키마와 실제 동작이 갈라진다.
- **strict + allowed**: 채택. 계약은 유지하고 교정 정보만 준다.

## Consequences

- Agent가 한 번 더 호출할 수 있다. 대신 잘못된 인자가 조용히 무시되지 않는다.
- 에러 payload가 조금 커진다.
- `allowed`는 schema properties에서 자동 생성되므로 tool을 추가해도 별도 목록을 관리하지 않는다.
