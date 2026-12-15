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
  A --> S[rag/summary.py]
  S --> R
  S --> L
  A --> P[rag/packaging.py]
  P --> R
  T --> R
  F --> AT[autotag.py]
  AT --> TR
  AT --> R
  F --> TR[tools/registry.py]
  TR --> AU[tools/audit.py]
  AU --> LF[(logs/tool_calls.jsonl)]
  M[MCP 클라이언트] -->|JSON-RPC POST /mcp| MC[tools/mcp.py]
  MC --> TR
  TR --> DF[tools/definitions.py]
  DF --> TH[tools/handlers.py]
  TH --> T
  TH --> R
  TH --> L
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
- 특정 글 요약(본문/댓글/전체)은 `rag/summary.py`가 담당한다.
- 청크 패키징(window)은 `rag/packaging.py`가 담당한다.
- Tool 스키마는 `tools/definitions.py`, 검증·실행은 `tools/registry.py`, 구현은 `tools/handlers.py`에 둔다.
- MCP 경계는 `tools/mcp.py` adapter가 맡는다. core `registry.run()`은 `{ok, result|error}`를 유지하고, adapter가 MCP `CallToolResult`로 변환한다.
- Tool 호출 로그의 redaction·rotation은 `tools/audit.py`가 맡는다. JSONL은 `logs/tool_calls.jsonl`에 남는다.
- Agent context 예산은 `agent/context.py`가 맡는다. tool/API는 full을 유지하고, LLM messages에 넣기 전에만 자른다.
- Agent 반복/재시도 판정은 `agent/ledger.py`, tool 결과 근거 수집은 `agent/evidence.py`, run 로그는 `agent/runlog.py`가 맡는다. run 로그는 원문 없이 redacted step 요약만 남긴다.
- 운영 청킹은 `rag/chunker.py`, 청킹 전략 비교 실험은 `rag/chunkers.py`와 `scripts/eval_chunking.py`가 맡는다. 실험은 임시 DB를 쓰고 `board.db`를 바꾸지 않는다.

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

제목이 명시된 글 요약은 검색 전에 `rag/summary.py`가 요청 범위(본문/댓글/전체)만 요약한다 ([ADR-0014](adr/0014-named-post-summary.md)).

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
  R->>R: Dense 코사인 → 글 단위 top-k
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

AI 도우미의 자유 질문은 Day 5부터 **Agent `auto`** 흐름을 사용한다. 위 RAG 흐름은 `/api/rag/ask` 직접 호출과 eval용으로 유지한다.

## Tool 호출 흐름 (Day 4)

```mermaid
sequenceDiagram
  participant A as Agent / HTTP
  participant R as tools.registry
  participant H as tools.handlers
  participant D as SQLite
  participant L as llm

  A->>R: run(name, arguments)
  R->>R: validate_arguments (필수·타입·범위)
  R->>H: handler(args)
  H->>D: repo.get_post / retriever
  H->>L: embed / chat
  H-->>R: result
  R->>R: _log_call (deque + stdout)
  R-->>A: {ok:true, result} / {ok:false, error}
```

## MCP 호출 흐름 (Day 4)

```mermaid
sequenceDiagram
  participant C as MCP 클라이언트
  participant M as tools.mcp
  participant R as tools.registry
  participant H as tools.handlers

  C->>M: POST /mcp tools/call
  M->>R: run(name, arguments)
  R->>H: handler(args)
  H-->>R: result / ToolError
  R-->>M: {ok, tool, result|error}
  M-->>C: {content, structuredContent, isError}
```

## Agent 실행 흐름 (Day 5)

```mermaid
sequenceDiagram
  participant U as 사용자/화면
  participant F as Flask
  participant R as RequestRouter
  participant A as AgentLoop
  participant W as workflows
  participant S as LlmToolSelector
  participant T as tools.registry
  participant L as CallLedger
  participant C as context
  participant E as Evidence
  participant G as runlog

  U->>F: POST /api/agent/run
  F->>R: route(payload)
  alt intent=writing_check
    R-->>F: workflow=writing_check
    F->>A: run(payload)
    A->>W: run_writing_check(draft, recorder)
    W->>T: detect_duplicate → suggest_title → suggest_tags
    W->>G: StepRecorder.record(step 1~3)
    W-->>A: duplicate/titles/tags + tools_used/failed
  else intent=post_summary
    R-->>F: workflow=post_summary
    F->>A: run(payload)
    A->>W: run_post_summary(question, post_id, recorder)
    W->>T: search_posts(query, limit=5)
    alt post_id 또는 명확한 top1
      W->>T: summarize_thread(post_id, scope)
      W-->>A: answer + sources
    else 후보가 비슷함
      W-->>A: needs_choice + candidates (partial)
    end
  else auto
    R-->>F: agent
    F->>A: run(payload)
    loop max_steps
      A->>C: apply_budget(messages)
      A->>S: select(messages, tools)
      S-->>A: tool_calls / final
      A->>L: check(tool, args)
      alt execute
        A->>T: run(name, args, trace_id, step)
        T-->>A: {ok, result|error}
        A->>L: record(response)
        A->>E: add(tool result)
        A->>C: limit_tool_result()
      else repeat
        A->>A: finalize without tools
      end
    end
    E-->>A: sources/related/max_score
  end
  A->>G: write(run summary + step details)
  A-->>U: 200 공통 envelope (status/trace_id/result)
```

- `intent`는 구조 신호다. 텍스트를 분류하지 않고 `writing_check`·`post_summary`처럼 명시된 경우만 workflow로 보낸다.
- `writing_check`는 LLM loop 없이 고정 tool 3단계를 실행한다. `steps=3`은 tool 단계 수다.
- `post_summary`는 제목이 불확실하면 `needs_choice`로 후보를 돌려주고, 선택된 `post_id`로 요약한다.
- 일반 `auto` 경로는 `LlmToolSelector`가 native function calling으로 다음 tool을 고른다.
- 일반 답변은 `Evidence`가 `search_posts`/`get_post`/`summarize_thread` 결과에서 `sources`/`related`를 채운다. 근거가 없으면 LLM 답변을 버리고 `insufficient`를 반환한다.
- 같은 `(tool, canonical args)`가 성공 후 반복되면 실행하지 않고 finalize한다. 오류는 1회만 재시도한다.
- global context가 24000자를 넘으면 오래된 tool 결과부터 stub으로 바꾼다. run 로그에는 `context_dropped`/`truncated`가 남는다.

## 데이터 모델

```mermaid
erDiagram
  posts ||--o{ comments : has
  posts ||--o{ chunks : derives
  posts ||--o{ post_ai_tags : derives
  comments ||--o{ chunks : derives
```

- `chunks.source_type`이 `post`면 `comment_id`가 없고, `comment`면 `comment_id`가 있다.
- `chunks`는 파생 데이터다. 원본은 `posts`와 `comments`이며 언제든 재생성할 수 있다.
- `post_ai_tags`는 AI가 만든 파생 태그다. 화면에는 `posts.tags`만 보이고, 검색에서 선택적으로 사용한다.

함수 단위 호출 순서와 카탈로그는 [함수 흐름](function_flow.md)에 있다.
