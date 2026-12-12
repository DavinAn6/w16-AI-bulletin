# AI 게시판 도우미

정글 AI 과정 과제 — 게시판 웹앱 위에 **RAG · MCP tool · Agent**를 붙이는 프로젝트.

- 진행 상황과 결정 사항: [`doc/2026-12-11-meeting.md`](doc/2026-12-11-meeting.md)
- 현재 단계: **Day 1 (게시판 기본)**

## 실행

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

cp .env.example .env      # 개발은 Ollama 기준으로 설정됨
.venv/bin/python app.py   # http://localhost:5001
```

DB는 `board.db` (SQLite)에 자동 생성됩니다.

## 테스트

```bash
.venv/bin/pytest -q
```

테스트마다 임시 SQLite 파일을 쓰고 끝나면 사라집니다.

## seed 데이터

```bash
# 1) LLM으로 30개 생성 (개발은 Ollama)
.venv/bin/python seed/generate.py --count 30 --batch 5

# 2) seed/posts.json 내용을 사람이 검수

# 3) DB에 삽입
.venv/bin/python seed/load.py --reset
```

`load`는 **가장 최근 글이 오늘이 되도록** 전체 날짜를 같은 간격만큼 shift합니다.
그래서 "이번 주" 같은 시간 필터가 데모 때마다 살아 있습니다. (데모 전 재실행 권장)

> 주의: `generate.py`는 `seed/posts.json`을 **덮어씁니다.** 검수·보강한 파일은 백업하세요.

## 인덱싱

```bash
.venv/bin/python -m rag.index          # 청크 없는 글만
.venv/bin/python -m rag.index --all    # 전체 재인덱싱
.venv/bin/python -m rag.index --post <id>
```

글 작성·댓글 작성 시 자동으로 인덱싱됩니다. 인덱싱이 실패해도 글은 저장되고 로그만 남습니다.

## 구조

```
app.py            Flask 엔트리 / API 라우트
repo.py           모든 SQL (DB 교체 지점)
schema.sql        posts · comments · chunks
config.py         .env 로딩
seed/             LLM 생성 + DB 삽입
static/           목록 · 상세 · 작성 · AI 도우미
doc/              회의록 / 결정 기록
```

## API

| Method | Path | 상태 |
|---|---|---|
| GET | `/api/posts` | ✅ |
| GET | `/api/posts/<id>` | ✅ |
| POST | `/api/posts` | ✅ |
| POST | `/api/posts/<id>/comments` | ✅ |
| POST | `/api/rag/ask` | ⏳ Day 3 |
| POST | `/api/agent/run` | ⏳ Day 5 |

## 다음 단계

- [x] Day 2: `llm.py` 단일 통로, 인덱싱(청킹·임베딩·저장), 증분 인덱싱
- [ ] Day 3: RAG 검색 + 출처 + 근거 부족 응답
- [ ] Day 4: tool 3개 이상 + 검증/에러/로그
- [ ] Day 5: Agent 루프 + 통합 시나리오
- [ ] README 확장 (구현 방식, 테스트 질문 5개, 한계)
