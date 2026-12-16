# Tag alias 후보 로그

이 문서는 실행 시점에 읽지 않는다. `tags.py`의 `TAG_ALIASES`에 사람이 승인한 항목만 반영한다.
새 후보는 날짜별 섹션에 append하고, 상태(`pending` / `accepted` / `rejected`)와 근거·메모를 남긴다.
승인한 항목은 사전에 반영하고 `accepted`로 표시한다. `rejected`는 이유를 남겨 같은 후보가 다시 올라오지 않게 한다.

## 2026-12-16

초기 점검: 저장된 태그 76종류, 모두 영문. 한국어 태그 검색 miss와 복수형/약어 표기 차이를 확인.

### 승인해서 기본 사전에 넣은 것

| 후보 | canonical | 근거 | 상태 | 메모 |
|---|---|---|---|---|
| `embeddings` | `embedding` | 복수형, 글 5개 vs 3개 | accepted | 기존 글은 alias 인식 필터로 매칭 |
| `db` | `database` | 동의어, 글 1개 vs 1개 | accepted | canonical은 `database`로 결정 |
| `임베딩`, `운영체제`, `문맥 교환` 등 | `embedding`, `os`, `context-switching` | 한국어 검색어 → 기존 영문 태그 | accepted | 전체 목록은 `tags.py`의 `TAG_ALIASES` |

### 검토 중 (pending)

| 후보 | 제안 canonical | 근거 | 상태 | 메모 |
|---|---|---|---|---|
| `teamwork` / `collaboration` | ? | 팀워크·협업 문맥 (5개 vs 3개) | pending | 하나로 합칠지 결정 필요 |
| `scheduler` / `scheduling` | ? | OS 스케줄링 문맥 (3개 vs 1개) | pending | 명사(구성요소)와 활동을 구분할지 결정 |
| `code_review` / `codequality` / `quality_assurance` | ? | 코드 품질 문맥 (4/1/1개) | pending | 리뷰 활동과 품질 보증을 별개로 둘지 결정 |
| `협업` | `teamwork` 또는 `collaboration` | 한국어 검색어 | pending | canonical 결정 후 추가 |
| `코드 품질` | `codequality` 또는 `quality_assurance` | 한국어 검색어 | pending | canonical 결정 후 추가 |

### 거절 (rejected)

| 후보 | 이유 | 상태 | 메모 |
|---|---|---|---|
| `프로세스` / `스레드` | 인접 개념 (4개 vs 5개) | rejected | 다른 개념이므로 합치지 않음 |
| `cache` / `redis` | 일반 개념과 특정 도구 | rejected | 동의어가 아님 |

### 다음 후보를 찾는 방법

- 현재는 수동 점검한다.
- 태그가 더 늘면 오프라인 제안 스크립트로 co-occurrence, 임베딩 유사도, LLM 제안 후보를 뽑아 이 문서에 추가한다.
- 런타임 자동 병합은 하지 않는다.
