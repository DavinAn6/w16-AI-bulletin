# 백로그

지금 하지 않는 일과, **조건이 되면** 할 일. 결정의 이유는 [ADR](adr/), 완료된 것은 [검증 기록](verification.md)에 있다.

과제 범위는 Day 5까지다. 그 이후 항목은 여기에 쌓아두고, 트리거가 오면 꺼낸다.

## 1. Day 4~5 (이번 주)

- [ ] MCP Tool 3개 이상 — `search_posts`, `get_post`, `suggest_tags`부터
- [ ] Tool 입력 검증, 구조화된 에러 응답, 호출 로그
- [ ] Agent 요청 유형 분류 (4가지 이상)
- [ ] Agent 루프: `MAX_STEPS`, 같은 (tool, args) 반복 감지, 실행 로그
- [ ] 최종 답변에 사용한 tool 목록 표시
- [ ] 통합 시나리오: 글 작성 → "AI로 점검" → 중복/제목/태그 제안
- [ ] 테스트 질문 5개와 실행 결과
- [ ] README "배운 점 / 한계" 작성

## 2. 조건이 되면 (확장)

| 항목 | 트리거 | 지금 안 하는 이유 | 관련 |
|---|---|---|---|
| 품질 기반 에스컬레이션 | eval + 판정 신호 + 예산 | 판정이 없으면 "항상 상위 모델" 또는 무작위가 된다 | — |
| LLM 요청 큐/레이트리밋 | 동시 사용자 증가 | 지금은 스레드가 LLM 응답을 기다린다 | — |
| async 워커 (gunicorn/uvicorn) | 동시 요청 수십 | 개발 서버의 스레드 한계 | — |
| 시맨틱 캐시 | 반복 질문이 많을 때 | 같은 질문에 비용이 중복된다 | — |
| 모델별 예산 관리 | 유료 전환/멀티 모델 | 무료 티어는 한도가 곧 예산 | — |
| LLM-as-judge | 평가 데이터셋 50문항+ | "자신 있어?"는 신뢰 불가. 기준 있는 채점만 유효 | — |
| 프롬프트 캐싱 | 반복되는 긴 system/tool 정의 | 지금은 이득이 작다 | — |
| 모델 라우팅 표 | eval 결과 | 비교 근거 없이 정하면 추측 | — |
| 리랭커 | hit@3 하락 | 현재 hit@3 10/10, 재정렬 이득 없음 | [ADR-0008](adr/0008-rag-answer-policy.md) |
| alias map | seed에 `운영체제`/`os` 혼용 등장 | 지금은 영어 태그 위주 | [ADR-0002](adr/0002-tags-free-text-normalization.md) |
| eval 50문항+ | 임계값 과적합 우려 | 현재 22문항 | [ADR-0008](adr/0008-rag-answer-policy.md) |
| 하이브리드 검색 (키워드+벡터) | 고유명사·에러코드 검색 실패 | 현재 의미 검색만 | [ADR-0001](adr/0001-sqlite-over-postgres.md) |
| 한국어 FTS/trigram | 정확 키워드 검색 필요 | 현재 `LIKE` | [ADR-0001](adr/0001-sqlite-over-postgres.md) |
| ANN(HNSW) / pgvector | 수만 청크 | 87청크는 전수 비교가 더 정확 | [ADR-0001](adr/0001-sqlite-over-postgres.md) |
| 큐 + 워커 | 동시 쓰기/대규모 | 34개엔 과함 | [ADR-0004](adr/0004-sync-indexing-separate-transaction.md) |
| 아웃박스 패턴 | 큐 도입 시 이벤트 유실 위험 | 큐와 함께 도입 | [ADR-0004](adr/0004-sync-indexing-separate-transaction.md) |
| 배치 임베딩 | 인덱싱 처리량 | 지금은 글 1개씩 | [ADR-0004](adr/0004-sync-indexing-separate-transaction.md) |
| 무중단 인덱스 swap | 재인덱싱 다운타임 | 현재 전체 4.4초 | [ADR-0005](adr/0005-reindex-on-model-change.md) |
| 댓글 페이지네이션 | 댓글 수백 개 | 현재 전부 로드 | — |
| 스트리밍 응답 | 체감 지연 | 현재 완성 후 반환 | — |
| 세션/대화 기록 | 멀티턴 UI | 현재 단발 질문 | — |

## 3. 명시적 비범위 (과제에서 안 함)

- 회원가입·로그인 — 과제 필수 범위 아님
- 글 수정·삭제 — RAG 인덱스 동기화 정책이 추가로 필요
- 관리자 페이지, 파일 첨부 — 학습 목표와 무관

## 4. 완료 (참고)

- Day 1: 게시판 CRUD + 화면 + seed 34개
- Day 2: LLM 단일 통로 + 청킹/임베딩/인덱싱 (87청크)
- Day 3: RAG 검색·답변·출처, 구조화 출력, eval 22문항, 임계값 0.55
