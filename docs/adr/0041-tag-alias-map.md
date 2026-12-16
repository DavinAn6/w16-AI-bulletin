# 태그 alias는 수동 사전으로 관리하고 검색 필터는 alias 그룹으로 매칭한다

- 상태: 확정
- 날짜: 2026-12-16
- 관련: [설계](../design.md), [ADR-0025](0025-tag-normalization-alias.md), [ADR-0024](0024-suggest-tags-fallback.md)

## Context

- 저장된 태그 76종류가 모두 영문이라 `tag=임베딩`, `tag=운영체제`, `tag=문맥 교환` 같은 한국어 태그 검색이 0건이었다.
- 같은 뜻의 표기가 갈린 태그도 있었다: `embedding`(3개 글) / `embeddings`(5개 글), `database`(1개) / `db`(1개).
- 태그는 임베딩 유사도만으로 자동 병합하면 `process`/`thread`, `scheduler`/`scheduling`처럼 인접하지만 다른 개념까지 합칠 위험이 있다.
- 기존 글의 표시 태그를 canonical로 바꾸면 화면 표시가 달라지고, 마이그레이션 없이 검색만 고칠 수도 있다.
- ADR-0025는 alias map을 보류했지만, 한국어 태그 검색 miss라는 트리거가 실제로 확인됐다.

## Decision

- **기본 사전은 사람이 관리한다.** `tags.py`의 `TAG_ALIASES`에 `alias -> canonical` 한 단계 매핑만 둔다.
  - alias 키는 정규화된 소문자·단일 공백 형태다.
  - canonical은 다시 alias가 되지 않는다(체인/순환 금지).
  - 영문 복수형·구분자 변형과 명확한 한국어→기존 영문 태그 매핑을 초기 사전에 포함한다.
- `normalize_tags()`는 기본 정규화(trim·# 제거·소문자·공백 축약) 후 alias를 적용하고, 그 다음 중복 제거·최대 5개 제한을 적용한다.
  - 새로 저장되는 글·AI 태그는 canonical로 저장된다.
- **기존 글 태그는 마이그레이션하지 않는다.** 대신 검색 필터가 alias 그룹을 함께 매칭한다.
  - `tag_variants(tag)`가 canonical과 그 canonical을 가리키는 alias 목록을 만든다.
  - `repo.list_posts_filtered`, `repo.count_posts`, `repo.all_chunks`의 `posts.tags`/`post_ai_tags` 필터가 `IN (alias 그룹)`을 사용한다.
  - `repo.tag_counts()`도 alias를 canonical로 합산한다.
- **후보는 로그 문서에 정리한다.** `docs/tag-alias-candidates.md`에 날짜별로 후보·근거·상태(`pending`/`accepted`/`rejected`)를 append한다.
  - 이 문서는 런타임에 읽지 않는다. 승인한 항목만 `TAG_ALIASES`에 반영한다.
  - 자동 후보 생성(임베딩/co-occurrence/LLM)은 오프라인 제안까지만 하고 런타임 자동 병합은 하지 않는다.
- OpenAI/LLM 기반 자동 alias 판단은 이번 범위에 넣지 않는다.

## Considered Options

- **기존 태그 마이그레이션**: 화면 표시까지 canonical로 통일되지만 기존 데이터 변경과 배포 순서가 필요하다.
- **검색 필터 alias 그룹 매칭**: 채택. 데이터 변경 없이 `임베딩` 검색이 `embedding`/`embeddings`를 모두 찾는다.
- **자동 병합**: 임베딩 유사도가 높은 `process`/`thread` 같은 다른 개념을 합칠 위험이 있어 제외한다.
- **수동 사전 + 후보 문서**: 채택. 결정적이고 감사 가능하며 유지비가 낮다.

## Consequences

- `tag=임베딩` 검색은 `embedding`과 기존 `embeddings` 글을 모두 찾는다. `tag=운영체제`는 `os`를 찾는다.
- 기존 글의 표시 태그(`embeddings`, `db`)는 그대로 남을 수 있다. 새 글/AI 태그는 canonical로 저장된다.
- `tag_counts()`와 `suggest_tags` fallback은 canonical 기준으로 합산된다.
- 사전에 없는 동의어·한국어 검색어는 여전히 별도 태그/0건으로 남는다. 필요하면 후보 문서에 추가하고 사람이 승인한다.
- 후보 문서의 `pending` 항목을 canonical로 결정하려면 별도 판단이 필요하다.
