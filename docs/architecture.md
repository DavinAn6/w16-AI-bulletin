# 아키텍처

GitHub에서 아래 다이어그램이 렌더링된다. (PNG 대신 Mermaid를 쓰면 diff로 변경을 볼 수 있다.)

## 전체 구조

```mermaid
flowchart LR
  B[브라우저] -->|REST| F[Flask app.py]
  F --> R[repo.py]
  R --> D[(SQLite board.db)]
  F --> I[rag/indexer.py]
  I --> R
  F --> A[rag/answer.py]
  A --> G[rag/grade.py]
  A --> T[rag/retriever.py]
  T --> M[rag/bm25.py]
  T --> R
  I --> L[llm.py]
  G --> L
  T --> L
  L -->|임베딩| O[Ollama bge-m3]
  L -->|채팅| Q[qwen3:8b / Gemini]
```

의존 규칙:

- HTTP/JSON은 `app.py`만 만진다.
- SQL은 `repo.py`만 만진다 (테스트의 마이그레이션 확인 제외).
- LLM 호출은 `llm.py`만 만진다 (seed 생성 포함).
- 검색·프롬프트·청킹은 `rag/` 안에 둔다.

## 인덱싱 흐름 (Day 2)

```mermaid
sequenceDiagram
  participant U as 사용자
  participant F as Flask
  participant I as indexer
  participant L as llm
  participant D as SQLite

  U->>F: POST /api/posts
  F->>D: 글 저장 (커밋)
  F->>I: submit(post_id)
  I->>D: 글 + 댓글 조회
  I->>I: 문서 변환 + 청킹
  I->>L: embed(chunks)
  L-->>I: 벡터 (L2 정규화)
  I->>D: chunks delete + insert
  F-->>U: 201 Created
```

인덱싱이 실패해도 글은 남는다. 청크가 0개인 글은 `reindex --missing`으로 복구한다.

## RAG 질의 흐름 (Day 3)

```mermaid
sequenceDiagram
  participant U as 사용자
  participant F as Flask
  participant R as retriever
  participant G as grade
  participant L as llm

  U->>F: POST /api/rag/ask
  F->>R: search(question)
  R->>L: embed(question)
  R->>R: Dense + BM25 → RRF
  R-->>F: top-k
  alt max(dense) < 0.55
    F-->>U: 근거 부족 + related
  else
    F->>G: grade_refs(question, top-k)
    G->>L: direct/case 분류 (제목+스니펫)
    G-->>F: direct / case
    F->>F: direct 없으면 partial
    F->>L: chat(prompt + direct)
    L-->>F: answer
    F-->>U: answer + sources + related + cases
  end
```

## 데이터 모델

```mermaid
erDiagram
  posts ||--o{ comments : has
  posts ||--o{ chunks : derives
  comments ||--o{ chunks : derives
```

- `chunks.source_type`이 `post`면 `comment_id`가 없고, `comment`면 `comment_id`가 있다.
- `chunks`는 파생 데이터다. 원본은 `posts`와 `comments`이며 언제든 재생성할 수 있다.

함수 단위 호출 순서와 카탈로그는 [함수 흐름](function_flow.md)에 있다.
