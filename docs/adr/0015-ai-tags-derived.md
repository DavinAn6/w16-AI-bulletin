# AI 태그는 표시 태그와 분리한 파생 테이블에 둔다

- 상태: 확정
- 날짜: 2026-12-12
- 관련: [설계](../design.md), [ADR-0002](0002-tags-free-text-normalization.md)

## Context

- 작성자가 `dp` 관련 글에 `dp` 태그를 깜빡할 수 있다. 그러면 태그 필터·lexical gate에서 빠진다.
- 이 프로젝트는 글 수정 기능이 없어서, 저장 후 잘못된 태그를 고칠 수 없다.
- 화면에는 작성자가 쓴 태그가 그대로 보여야 한다.
- AI가 뽑은 태그는 틀릴 수 있고, 모델이 바뀌면 다시 생성해야 한다.

## Decision

- `posts.tags`는 **작성자 표시·필터용**으로 그대로 둔다.
- AI 태그는 **파생 테이블** `post_ai_tags(post_id, tag, model, created_at)`에 저장한다.
- 글 저장 후 `AUTO_TAG=1`이면 `suggest_tags` tool로 AI 태그를 생성해 저장한다.
  - 실패해도 글 저장은 성공한다.
  - 기존 글은 `scripts/backfill_ai_tags.py`로 재생성한다.
- `GET /api/posts/<id>`에는 AI 태그를 노출하지 않는다.
- `search_posts(tag=..., include_ai_tags=true)`처럼 **내부 검색에서만** 선택적으로 사용한다.
- `post_ai_tags`는 `chunks`처럼 언제든 지우고 다시 만들 수 있는 데이터로 취급한다.

## Considered Options

- **작성자 태그에 AI 태그를 합쳐 저장**: 화면이 오염되고, 작성자 의도와 AI 추측이 섞인다.
- **`posts.ai_tags` JSON 컬럼**: 간단하지만 재생성·모델 버전 관리가 약하다.
- **AI 태그를 문서 텍스트에 넣고 재인덱싱**: 검색 효과는 좋지만 태그 변경마다 재인덱싱이 필요하다.
- **파생 테이블 + 선택적 검색 사용**: 채택.

## Consequences

- 태그가 누락된 글도 AI 태그로 검색할 수 있다.
- 표시 태그는 작성자가 쓴 그대로 유지된다.
- 글 저장 시 LLM 호출 1회가 추가된다 (로컬 8B 기준 1~2초). 테스트에서는 `AUTO_TAG=0`.
- AI 태그가 틀리면 검색 오탐이 늘 수 있다. lexical gate는 dense 하한(0.45)과 grading으로 보완한다.
- 태그 필터 기본값은 작성자 태그만이다. AI 태그 필터는 명시적으로 `include_ai_tags=true`일 때만 켠다.
- AI 태그를 임베딩 문서에 넣는 것은 아직 하지 않는다. 필요하면 재인덱싱과 함께 검토한다.
