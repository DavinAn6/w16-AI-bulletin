# 테스트는 unit/API + schema contract, 실제 LLM은 eval 스크립트로 둔다

- 상태: 확정
- 날짜: 2026-12-14
- 관련: [설계](../design.md), [ADR-0018](0018-custom-tool-validation.md), [ADR-0027](0027-strict-validation-allowed.md)

## Context

- 기본 pytest는 mock과 임시 DB로 빠르고 결정적이다.
- 실제 LLM 품질은 `scripts/eval_retrieval.py`, `eval_answer.py`, `eval_duplicate.py`가 담당한다.
- tool 정의와 validator/list_tools 사이의 drift를 잡는 테스트가 없었다.
- 실제 Ollama 호출을 pytest에 넣으면 느리고 flaky하며 CI 부담이 커진다.

## Decision

- 기본 pytest는 unit/API mock으로 유지한다.
- tool schema contract 테스트를 추가한다.
  - name·description·inputSchema·handler 존재
  - `required`가 `properties`의 부분집합
  - 지원 타입(string/integer/boolean)과 min/max 일관성
  - default가 자기 schema를 통과
  - `list_tools()`와 `TOOLS`, MCP `tools/list` 일치
- 실제 LLM 동작은 eval 스크립트로 확인한다. pytest에는 넣지 않는다.
- 느린 통합 테스트가 필요해지면 opt-in marker/스크립트로 분리한다.

## Considered Options

- **현재 유지**: 빠르지만 schema drift를 놓친다.
- **Ollama integration을 pytest에 추가**: 현실적이지만 느리고 flaky하다.
- **E2E 브라우저**: 사용자 흐름은 좋지만 환경 의존이 크다.
- **schema contract + eval scripts**: 채택. 빠른 기본 테스트와 실제 모델 검증을 분리한다.

## Consequences

- schema 오타·default 범위 오류·MCP 노출 불일치를 빠르게 잡는다.
- 업무 로직·LLM 품질은 contract 테스트가 잡지 못한다. 기존 handler/API 테스트와 eval이 보완한다.
- 실제 모델 테스트를 추가하려면 별도 marker/CI 잡이 필요하다.
