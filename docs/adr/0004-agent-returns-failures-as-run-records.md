# Agent는 처리된 실패도 HTTP 200 실행 기록으로 반환한다

`POST /api/agent/run`은 Tool 실패, Gemini 호출 실패, LLM 출력 오류처럼 예상하고 처리한 실패도 HTTP 200으로 응답한다. 응답 본문의 `status`(`ok`, `partial`, `failed`, `needs_input`, `unsupported`)로 결과를 구분한다. 422는 입력 검증 실패에만, 500은 예상하지 못한 예외에만 쓴다. LMS는 Tool 실패 이유를 최종 답변에 반영하고 사용한 Tool 목록을 표시하도록 요구한다. 실패를 4xx·5xx로 보내면 `detail` 문자열만 남아서, 실패하기까지 실행한 Tool과 각 실패 이유를 사용자에게 보여 줄 수 없다.

## Considered Options

- **기존 `/api/rag/ask` 관례 (Index 문제 503, AI 호출·출력 오류 502)**: 기존 API와 일관되고 HTTP Status만으로 실패를 알 수 있다. 대신 실패한 실행의 Tool Trace와 부분 결과를 응답에 담을 수 없다.

## Consequences

- 프런트엔드는 HTTP 성공 여부가 아니라 `status`를 보고 결과, 안내 문구, 실패를 나눠 표시해야 한다.
- 모니터링이나 테스트에서 HTTP Status만 보면 Agent 실패를 놓친다. `status`와 `logs/agent.log`를 함께 확인한다.
- `/api/rag/ask`는 기존 502·503 관례를 유지한다. 같은 RAG 실패라도 두 API의 HTTP Status가 다르다.
