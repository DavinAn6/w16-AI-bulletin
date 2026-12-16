# 백로그

지금 하지 않는 일과, **조건이 되면** 할 일. 결정의 이유는 [ADR](adr/), 완료된 것은 [검증 기록](verification.md)에 있다.

과제 범위는 Day 5까지다. 그 이후 항목은 여기에 쌓아두고, 트리거가 오면 꺼낸다.

## 1. Day 4~5 (이번 주)

- [x] MCP Tool 3개 이상 — `search_posts`, `get_post`, `detect_duplicate`, `suggest_title`, `suggest_tags`, `weekly_report`, `summarize_thread`
- [x] Tool 입력 검증, 구조화된 에러 응답, 호출 로그
- [x] Day 5 설계 메모 초안 (`docs/plans/day5-agent-design.md`)
- [x] Agent 요청 유형 분류 설계: UI/API intent + LLM tool 선택 ([ADR-0030](adr/0030-day5-request-intent.md))
- [x] Agent tool 선택/모델 seam 설계: native function calling + default/None policy ([ADR-0031](adr/0031-day5-default-model-seam.md))
- [x] Agent loop 종료 설계: LLM turn 기준 + forced final ([ADR-0032](adr/0032-day5-loop-end.md))
- [x] Agent 반복 감지 설계: run-level CallLedger + 정규화 args ([ADR-0033](adr/0033-day5-call-ledger.md))
- [x] Agent 로그/context 설계: JSONL run 로그 + global 24000자 ([ADR-0034](adr/0034-day5-agent-log-context.md))
- [x] Agent 실패 답변 설계: status 기반 best-effort ([ADR-0035](adr/0035-day5-failure-answer.md))
- [x] write AI 점검 설계: `/api/agent/run` intent=writing_check ([ADR-0036](adr/0036-day5-write-check.md))
- [x] Agent 응답 계약 설계: 공통 envelope + route별 result ([ADR-0037](adr/0037-day5-agent-response.md))
- [x] Agent loop skeleton + fake selector/executor 테스트
- [x] native function calling adapter (`llm.chat_tools` + `LlmToolSelector`)
- [x] Agent 요청 유형 구조 라우팅 (`RequestRouter`: auto/writing_check)
- [x] writing_check workflow + `/api/agent/run` 501 제거
- [x] Agent 루프: run-level `CallLedger`, global context 예산, 실행 로그
- [x] Agent run 로그 API (`GET /api/agent/runs`)
- [x] write 화면 "AI로 점검" 연결
- [x] compose_draft tool + write 화면 "AI 초안 채우기" (저장 분리)
- [x] "이번 주 RAG 관련 글" 질문에서 `search_posts(days=7, query/tag)` 선택 유도
- [x] 최종 답변에 사용한 tool 목록 표시
- [x] 제목 없는 글 요약: `search_posts` 후보 → `needs_choice` → 사용자 선택 → `summarize_thread`
- [x] 후보에 `comment_count` 포함
- [x] LLM_FAILED 분리 (provider 오류 → tool/Agent 502, 일반 tool 예외는 TOOL_FAILED 500)
- [x] 한영 태그 alias map (`TAG_ALIASES`) + 후보 문서(`docs/tag-alias-candidates.md`) + alias 인식 필터
- [x] 통합 시나리오: 글 작성 → "AI로 점검" → 중복/제목/태그 제안
- [x] 일반 Agent tool 결과 → sources/related/max_score + 근거 없음 거부
- [x] AI 도우미 "글 요약" 후보 선택 UI
- [x] Agent eval 스크립트 (5문항)
- [x] AI 도우미 자유 질문을 Agent auto로 전환 (RAG API는 유지)
- [x] snippet/요약 구분 + top1 상대 margin으로 무관 검색 결과 제외
- [x] 테스트 질문 5개와 실행 결과 (Agent eval 5/5)
- [ ] README "배운 점 / 한계" 작성

## 2. 조건이 되면 (확장)

| 항목 | 트리거 | 지금 안 하는 이유 | 관련 |
|---|---|---|---|
| 품질 기반 에스컬레이션 | eval + 판정 신호 + 예산 | 판정이 없으면 "항상 상위 모델" 또는 무작위가 된다 | — |
| LLM 요청 큐/레이트리밋 | 동시 사용자 증가 | 지금은 스레드가 LLM 응답을 기다린다 | — |
| 토큰 사용량/비용 로그 | 유료 모델 전환 | 지금은 로컬이라 비용이 0이다 | — |
| async 워커 (gunicorn/uvicorn) | 동시 요청 수십 | 개발 서버의 스레드 한계 | — |
| 정확 캐시 | 반복 질문이 많을 때 | 지금은 매번 LLM을 부른다 | — |
| 시맨틱 캐시 | 반복 질문이 많을 때 | 같은 질문에 비용이 중복된다 | — |
| 모델별 예산 관리 | 유료 전환/멀티 모델 | 무료 티어는 한도가 곧 예산 | — |
| LLM-as-judge | 평가 데이터셋 50문항+ | "자신 있어?"는 신뢰 불가. 기준 있는 채점만 유효 | — |
| 프롬프트 캐싱 | 반복되는 긴 system/tool 정의 | 지금은 이득이 작다 | — |
| 모델 라우팅 표 | eval 결과 | 비교 근거 없이 정하면 추측 | — |
| Intent classifier/router | 모델 라우팅 표가 생기면 | 지금은 단일 모델·tool 7개, 추가 LLM 호출 이득 작음 | [Day 5 설계 메모](plans/day5-agent-design.md) |
| Multi-model StepPolicy | 모델 2개 이상 + eval 표 | 현재 default/None policy만 구현 | [ADR-0031](adr/0031-day5-default-model-seam.md) |
| 리랭커 | top-3 오탐이 늘거나 hit@3 하락 | 현재 hit@3 11/11, 오탐 1건 | [ADR-0012](adr/0012-dense-only-ranking.md) |
| Hierarchical parent-child 전환 | 긴 글 비중↑ 또는 context 부족 반복 | 실험은 chunk@3/context@3 동일, 청크 +48%·인덱싱 +21% | [ADR-0038](adr/0038-chunking-strategy-experiment.md) |
| Semantic chunking 재시도 | 더 나은 splitter/문서 구조 | 단순 centroid threshold는 느리고 긴 글 recall 하락 | [ADR-0038](adr/0038-chunking-strategy-experiment.md) |
| eval 50문항+ | 임계값 과적합 우려 | 현재 42문항 (tune 23 + held-out 19) | [ADR-0008](adr/0008-rag-answer-policy.md) |
| 소스 정밀도 평가 (avoid) | 혼동 질문 발견 | 지금은 hit@3만 보고 오탐은 안 본다 | — |
| 생성 품질 eval (LLM judge) | 답변 품질 문제 발견 | 결정적 answer eval은 있지만 말투·귀속 자동 채점은 없다 | [ADR-0010](adr/0010-answer-voice-attribution.md) |
| 한국어 FTS/trigram | 정확 키워드 검색 필요 | 현재 `LIKE` | [ADR-0001](adr/0001-sqlite-over-postgres.md) |
| ANN(HNSW) / pgvector | 수만 청크 | 195청크는 전수 비교가 더 정확 | [ADR-0001](adr/0001-sqlite-over-postgres.md) |
| 큐 + 워커 | 동시 쓰기/대규모 | 57개엔 과함 | [ADR-0004](adr/0004-sync-indexing-separate-transaction.md) |
| 아웃박스 패턴 | 큐 도입 시 이벤트 유실 위험 | 큐와 함께 도입 | [ADR-0004](adr/0004-sync-indexing-separate-transaction.md) |
| 배치 임베딩 | 인덱싱 처리량 | 지금은 글 1개씩 | [ADR-0004](adr/0004-sync-indexing-separate-transaction.md) |
| 무중단 인덱스 swap | 재인덱싱 다운타임 | 현재 전체 4.4초 | [ADR-0005](adr/0005-reindex-on-model-change.md) |
| MCP transport 보강 | 외부 MCP 클라이언트/stdio·SSE 필요 | 현재 HTTP JSON-RPC adapter만, core는 재사용 | [ADR-0019](adr/0019-mcp-adapter.md) |
| 감사 로그 DB | 통계·감사·다중 프로세스 필요 | 현재 redacted JSONL, 조회 API는 메모리 100건 | [ADR-0020](adr/0020-tool-call-log.md) |
| browse 페이지네이션 | 조건 조회 결과가 limit 초과 | 현재 `offset` 없음 | [ADR-0021](adr/0021-search-posts-modes.md) |
| 달력 날짜 필터 | "어제"를 정확히 지정해야 함 | 현재 `days`는 최근 N일 | [ADR-0021](adr/0021-search-posts-modes.md) |
| duplicate eval 확장 | 라벨 45쌍은 작음 | threshold 재측정 | [ADR-0023](adr/0023-duplicate-levels.md) |
| 태그 품질 eval | fallback/LLM 태그 품질 검증 필요 | 지금은 수동 확인 | [ADR-0024](adr/0024-suggest-tags-fallback.md) |
| 태그 alias 자동 제안 스크립트 | 태그 종류가 많아져 수동 탐색이 어려울 때 | 지금은 76개·수동 사전 + 후보 문서로 충분 | [ADR-0041](adr/0041-tag-alias-map.md) |
| HTTP 인증/token | 외부 MCP/원격 배포 필요 | localhost 전제, 인증 없음 | [ADR-0026](adr/0026-http-localhost-only.md) |
| Ollama integration pytest | 실제 모델 회귀를 CI에서 | 느리고 flaky, 현재 eval 스크립트로 대체 | [ADR-0028](adr/0028-test-strategy-schema-contract.md) |
| Agent 요청 유형 규칙 분류 | LLM만으로 불안정 | 현재 설계 메모의 열린 결정 | [ADR-0029](adr/0029-day5-design-first.md) |
| 배포용 debug off | 외부 노출 | 현재 localhost `debug=True` | [ADR-0026](adr/0026-http-localhost-only.md) |
| 댓글 페이지네이션 | 댓글 수백 개 | 현재 전부 로드 | — |
| 스트리밍 응답 | 체감 지연 | 현재 완성 후 반환 | — |
| 세션/대화 기록 | 멀티턴 UI | 현재 단발 질문 | — |

### 2-1. 비용 최적화 순서 (호스티드 전환 시)

1. **토큰/비용 로그** — `usage`를 저장해야 최적화를 측정할 수 있다.
2. **정확 캐시** — 같은 질문은 재사용. 새 글·댓글로 답이 달라지므로 인덱스 버전을 키에 넣는다.
3. **모델 라우팅** — 분류/태그는 저가, 답변/중복 판단은 중급. eval로 저가 모델이 충분한지 확인한 뒤. 라우팅 표가 생기면 intent classifier/router를 함께 검토한다.
4. **프롬프트 캐싱** — 호스티드 + 시스템/도구 정의가 길어질 때.
5. **시맨틱 캐시** — 비슷한 질문 재사용. 오탐과 무효화 정책이 필요해 마지막.
6. **배치 API** — seed 생성·재인덱싱 같은 오프라인 작업.

**다음 후보 (사용자 선택, 2026-12-12)**: 정확 캐시, 프롬프트 캐싱. 호스티드 전환 시 먼저 적용한다.

**증류(distillation)** 는 큰 모델의 출력으로 작은 모델을 파인튜닝하는 작업이다. 데이터셋·학습·서빙이 필요해 이 과제 범위 밖이다.

## 3. 명시적 비범위 (과제에서 안 함)

- 회원가입·로그인 — 과제 필수 범위 아님
- 글 수정·삭제 — RAG 인덱스 동기화 정책이 추가로 필요
- 관리자 페이지, 파일 첨부 — 학습 목표와 무관

## 4. 완료 (참고)

- Day 1: 게시판 CRUD + 화면 + seed 34개
- Day 2: LLM 단일 통로 + 청킹/임베딩/인덱싱 (87청크)
- Day 3: RAG 검색·답변·출처, 구조화 출력, eval 23문항, 임계값 0.55
- Day 3 추가: WAL, 3단계 판정
- Day 3 정리: 하이브리드(Dense+BM25+RRF) → Dense 단일 ([ADR-0012](adr/0012-dense-only-ranking.md))
- Day 3 보강: 청크 패키징 A/B → MMR 기본 ([ADR-0017](adr/0017-mmr-default.md))
- Day 4: in-process registry tool 7개 + 검증·구조화 에러·호출 로그 ([ADR-0013](adr/0013-mcp-tool-registry.md))
- Day 4 보강: AI 태그 파생 테이블 `post_ai_tags` ([ADR-0015](adr/0015-ai-tags-derived.md))
- Day 4 보강: 입력 검증은 custom validator 유지 ([ADR-0018](adr/0018-custom-tool-validation.md))
- Day 4 보강: MCP JSON-RPC adapter + `POST /mcp` ([ADR-0019](adr/0019-mcp-adapter.md))
- Day 4 보강: redacted JSONL 호출 로그 + `trace_id`/`step` ([ADR-0020](adr/0020-tool-call-log.md))
- Day 4 보강: `search_posts` 의미 검색 + 조건 조회 두 모드 ([ADR-0021](adr/0021-search-posts-modes.md))
- Day 4 보강: `get_post` full + Agent context limit 모듈 ([ADR-0022](adr/0022-agent-context-limit.md))
- Day 4 보강: duplicate 45쌍 eval + threshold sweep (`eval/duplicate_pairs.json`)
- Day 4 보강: `detect_duplicate` 3단계(0.80/0.70) + 후보 항상 반환 ([ADR-0023](adr/0023-duplicate-levels.md))
- Day 4 보강: `suggest_tags` LLM + 기존 태그 fallback, autotag 재사용 ([ADR-0024](adr/0024-suggest-tags-fallback.md))
- Day 4 보강: HTTP tool/MCP localhost 전제 문서화 ([ADR-0026](adr/0026-http-localhost-only.md))
- Day 4 보강: strict 검증 + allowed 키 안내 ([ADR-0027](adr/0027-strict-validation-allowed.md))
- Day 4 보강: tool schema contract 테스트 30개 ([ADR-0028](adr/0028-test-strategy-schema-contract.md))
- Day 3 추가: 2콜 direct/case grading (`RAG_GRADE`)
