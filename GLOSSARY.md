# 용어집

같은 것을 같은 단어로 부르기 위한 목록. 대화·코드·문서·발표에서 아래 표기를 쓴다.

## 게시판

**Post (게시글)** — 작성자가 제목·본문·태그를 붙여 올린 글.
_Avoid_: 글, article, thread

**Comment (댓글)** — 하나의 Post에 달린 짧은 글.
_Avoid_: reply, 답글

**Tag (태그)** — Post의 주제를 나타내는 짧은 키워드. 저장 시 소문자로 정규화된다.
_Avoid_: category, label

**Tag alias** — 같은 뜻의 다른 태그 표기를 canonical 태그로 연결하는 사전 항목. 사람이 `TAG_ALIASES`에 승인해 넣는다.
_Avoid_: 태그 자동 번역, 동의어 자동 병합

## RAG

**Chunk (청크)** — RAG 검색 단위로 자른 텍스트 조각. Post 또는 Comment에서 파생된다.
_Avoid_: 조각, 파트, segment

**Chunking (청킹)** — 원문을 검색 단위인 Chunk로 나누는 일. 경계를 어디서 잡는지가 검색 품질을 좌우한다.
_Avoid_: 분할 작업, 자르기

**Fixed-size chunking** — 글자/토큰 수를 고정해 자르는 방식. 단순하지만 문장 중간에서 끊길 수 있다.
_Avoid_: 균등 분할, 기본 청킹

**Semantic chunking** — 문장 임베딩 유사도를 보고 주제가 바뀌는 지점에서 자르는 방식. 임베딩 비용과 threshold 조정이 필요하다.
_Avoid_: 의미 분할, AI 청킹

**Parent-child chunking (Hierarchical)** — 큰 parent(글/섹션)와 작은 child를 함께 두고, child로 검색한 뒤 parent를 context로 확장하는 방식.
_Avoid_: 계층 청킹, 큰 청크

**Overlap** — 이웃한 청크가 일부 문장/토큰을 겹쳐 경계에서 잃는 문맥을 줄이는 기법.
_Avoid_: 중복 청크, 겹치기

**Embedding (임베딩)** — 텍스트를 의미 공간의 숫자 벡터로 바꾼 것. 같은 모델로 만든 것끼리만 비교한다.
_Avoid_: 벡터값, feature

**Indexing (인덱싱)** — Post/Comment를 Chunk와 Embedding으로 바꿔 저장하는 일. 파생 데이터이므로 언제든 다시 만들 수 있다.
_Avoid_: 색인 작업, 전처리

**RAG** — 검색한 근거를 프롬프트에 넣어 답하게 하는 방식. Retrieval-Augmented Generation.
_Avoid_: 검색 AI, 지식 주입

**Retrieval (검색)** — 질문 벡터와 가까운 Chunk를 찾는 단계.
_Avoid_: 조회, lookup

**Grader (분류)** — 검색 결과가 질문에 직접 답하는지(direct) 사례인지(case) 판정하는 단계.
_Avoid_: 필터, 랭커

**MCP (Model Context Protocol)** — LLM 애플리케이션에 tool·리소스를 노출하는 규약. 이 프로젝트는 전송 계층 없이 스키마만 MCP 스타일로 맞췄다.
_Avoid_: 플러그인 API

**Tool** — Agent가 호출할 수 있는 함수. 이름·설명·`inputSchema`를 가진다.
_Avoid_: API, 엔드포인트

**inputSchema** — Tool 인자의 JSON Schema. registry가 이 스키마로 타입·필수·범위를 검증한다.
_Avoid_: 파라미터 목록

## AI 기능

**Tool** — 모델이 호출을 요청하고 서버가 실행하는 함수. 모델은 실행하지 않는다.
_Avoid_: 함수 호출, API

**MCP** — Tool을 AI 앱과 주고받는 표준 규격. 모델과 무관하다.
_Avoid_: 플러그인, 컨텍스트 전달

**Agent** — 모델이 다음 단계를 정하고, 서버가 실행·기록하는 루프.
_Avoid_: 봇, 자동화

**CallLedger** — Agent run 하나의 tool 호출 기록. `(tool, canonical args)`가 같으면 성공은 skip, 오류는 1회만 재시도한다.
_Avoid_: 호출 캐시, 중복 로그

**Context budget (컨텍스트 예산)** — LLM messages에 넣을 최대 글자 수. 초과하면 오래된 tool 결과부터 stub으로 바꾼다.
_Avoid_: 토큰 제한, 프롬프트 압축

**Run log (실행 로그)** — Agent run 1회의 route/status/tool/duration을 남긴 `logs/agent_runs.jsonl` 한 줄.
_Avoid_: 디버그 로그, 트레이스

**Evidence (근거)** — tool 결과에서 뽑은 `sources`/`related`/`max_score`. Agent 최종 답변이 게시판 근거를 가졌는지 판단한다.
_Avoid_: 참고자료, 컨텍스트

**needs_choice (후보 선택)** — 제목이 불확실한 글 요약에서 여러 후보 중 하나를 사용자가 고르는 중간 상태.
_Avoid_: 재질문, 선택 대기

**post_summary** — 제목이 없는 요약 요청을 검색 후보 선택 또는 `summarize_thread`로 처리하는 workflow.
_Avoid_: 글 요약 API, 요약 모드

**Intent (의도)** — 요청이 어떤 기능을 원하는지 나타내는 구조 신호(`auto`, `writing_check` 등). 텍스트 분류기가 아니라 router 입력이다.
_Avoid_: 의도 분류, 카테고리

**Workflow** — LLM의 tool 선택 없이 정해진 tool 순서를 실행하는 Agent 경로.
_Avoid_: 파이프라인, 체인

**writing_check** — write 화면의 AI 점검 workflow. `detect_duplicate` → `suggest_title` → `suggest_tags`를 한 trace로 실행한다.
_Avoid_: 글 검사, 첨삭

**compose_draft** — write 화면의 AI 초안 tool. 관련 글 검색·열람·태그 제안을 바탕으로 `{title, body, tags}`만 반환하고 저장하지 않는다.
_Avoid_: 자동 저장, 글 생성기

**Source (출처)** — 답변이 근거로 사용한 Post 또는 Comment.
_Avoid_: 참고자료, 레퍼런스
