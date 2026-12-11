# Tag는 별도 테이블 없이 post_tags에 문자열로 저장한다

Tag는 `tags` 마스터 테이블 없이 `post_tags(post_id, name)` 한 테이블에 소문자 문자열로 저장한다. 이 프로젝트에서 Tag가 쓰이는 곳은 저장, Tag 검색(`WHERE name = ?`), 집계(`GROUP BY name`), 기존 Tag 목록 조회(`SELECT DISTINCT name`)뿐이며, Tag 이름 변경이나 Tag별 속성 같은 기능은 없다. 정규화된 `tags` + `post_tags` 구조는 저장할 때 "Tag 조회 또는 생성 → 연결" 단계와 조회 시 JOIN이 하나씩 늘어나지만 이 프로젝트에서는 그 대가로 얻는 이점이 없다.

## Considered Options

- `tags(id, name)` + `post_tags(post_id, tag_id)`: Tag가 한 곳에만 저장되어 이름 변경이 쉽지만, 수정 기능이 없으므로([ADR-0001](0001-post-comment-append-only.md)) 쓸 일이 없다.
- `posts.tags`에 JSON 문자열 저장: 테이블은 줄지만 Tag 검색·집계에 SQLite JSON 함수(`json_each`)가 필요하고 Post–Tag 관계가 Schema에 드러나지 않는다.

## Consequences

- Tag 이름이 행마다 중복 저장된다. 30~수십 개 글 규모에서는 문제가 되지 않는다.
- 나중에 Tag에 속성(설명, 별칭 등)이 필요해지면 `tags` 테이블을 도입하는 Migration이 필요하다.
