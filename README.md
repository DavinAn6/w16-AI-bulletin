# 자취 생활 Q&A

자취 생활 게시글을 근거로 답하는 AI 게시판 학습 프로젝트입니다. 게시판·웹 화면·seed 데이터, AI 요약·embedding 색인, RAG 질의응답과 로컬 MCP 도구를 구현했습니다. LangGraph Agent가 작성 화면과 AI 생활 도우미에서 요청을 처리합니다.

HTML·CSS·Vanilla JavaScript에서 Fetch로 Flask API를 호출합니다. MongoDB Atlas에 글과 댓글을 저장하고 Atlas Vector Search, OpenAI, LangChain, LangGraph 및 MCP Python SDK를 사용합니다.

첫 실행에서는 아래 설치와 seed 적재를 마친 뒤 [AI 환경 설정](#환경-설정)과 [재색인](#전체실패-게시글-재색인)을 진행하세요. 검색 인덱스가 READY가 되면 작성 화면에서 AI 점검을 시연할 수 있습니다. [실제 Agent 평가와 시연 결과](#실제-agent-평가와-시연-결과)를 함께 확인하세요.

## 실행

Python 3.11 이상을 사용합니다. Docker는 필요 없으며 MongoDB Atlas Free 클러스터에 연결합니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`.env.example`을 참고해 루트의 `.env`에 설정합니다. 이미 `.env`가 있다면 덮어쓰지 않습니다.

```dotenv
MONGODB_URI="Atlas에서 복사한 연결 문자열"
MONGODB_DB=living_qa
```

비밀번호가 URI에 직접 들어가면 특수문자를 URL 인코딩해야 합니다. 다운로드한 자격 증명 파일의 `MONGODB_USERNAME`, `MONGODB_PASSWORD`와 URI 내 `${MONGODB_USERNAME}`, `${MONGODB_PASSWORD}`, `<db_password>` 자리도 지원합니다. `.env`는 Git에 올리지 않습니다. 게시판 기본 기능만 사용할 때는 OpenAI API 키가 필요하지 않습니다.

```powershell
.\.venv\Scripts\python.exe scripts/seed.py
.\.venv\Scripts\python.exe -m flask --app app run
```

서버 주소는 `http://127.0.0.1:5000`입니다. 브라우저에서 접속해 게시판을 이용합니다. Atlas의 현재 공인 IP 허용 설정과 DB 사용자의 읽기·쓰기 권한이 필요합니다.

## 웹 화면

- `/#posts`: 제목·작성자·태그·작성일·댓글 수를 표시하는 최신순 목록과 새로고침.
- `/#posts/<id>`: 본문·댓글 조회와 댓글 등록. 새로고침하거나 상세 URL로 직접 접속해도 같은 글을 조회합니다.
- `/#write`: 제목·닉네임·본문·쉼표로 구분한 태그 입력 후 저장. 저장하면 생성된 글 상세로 이동합니다.
- `/#assistant`: 게시판 기반 질문 답변과 참고 게시글 ID·제목·상세 링크. 근거가 없으면 근거 부족을 표시합니다.

상세 화면에서 AI 요약, AI 도우미에서 RAG 질의응답을 실행할 수 있습니다. 작성 화면의 AI 점검과 생활 도우미는 Agent를 호출합니다. 입력 오류 시 내용을 유지하고 오류를 안내하며, 처리 중에는 중복 제출을 막습니다. 글·댓글·태그·AI 응답은 `textContent`로 표시해 HTML로 실행하지 않습니다. 모바일에서는 안내 사이드바를 숨기고 한 열로 표시합니다.

## 코드 구성과 책임

브라우저는 `app/static/js/app.js`를 ES 모듈로 불러옵니다. 별도 빌드 없이 Flask에서 실행합니다.

| 프런트엔드 모듈 | 역할 |
| --- | --- |
| `app.js` | 초기화, URL 해시 라우팅, 화면 전환 |
| `common.js` | HTTP 요청, 태그 처리, 참고 글과 추천 결과 표시 |
| `posts.js` | 목록·상세 조회, 글·댓글 등록, 요약 |
| `assistant.js` | AI 생활 도우미 질문과 답변, 요청 취소 |
| `review.js` | 작성 초안 점검, 추천 제목과 태그 적용 |

| 파일 | 책임 |
| --- | --- |
| `app/config.py` | 프로젝트 루트의 `.env`와 프로세스 환경 변수 병합(환경 변수 우선), DB·모델·벡터 인덱스 기본값 관리 |
| `app/services.py` | Flask 앱과 MCP 서버가 각각 DB·AI 객체를 생성하고 재사용하는 공통 코드. 직접 생성한 MongoDB 연결만 정리 |
| `app/db.py` | MongoDB URI의 자격 증명 인코딩·치환과 DB 연결 |
| `app/routes.py` | HTTP 요청·JSON 해석, 서비스 호출, 응답 상태와 헤더 구성 |
| `app/board_service.py` | 글·댓글 저장 후 색인 갱신, 요약 캐시 조회·저장 등 게시판 작업 흐름 |
| `app/posts.py` | 게시글·댓글 입력 검증, MongoDB CRUD, API용 데이터 직렬화 |
| `app/errors.py` | HTTP에 의존하지 않는 입력 오류·게시글 없음 예외 정의 |
| `app/__init__.py` | Flask 앱 구성, 공통 예외를 HTTP 상태와 JSON 오류로 변환 |
| `app/summary.py` | 요약 지침, 입력 6000토큰 제한과 출력 600토큰 설정 |
| `app/retrieval.py` | Atlas 벡터 검색, 활성 색인 필터, 검색 기준과 LangChain BoardRetriever |
| `app/rag.py` | context 구성, RAG 지침과 출처 스키마, 답변 검증, LangChain 체인 |
| `app/llm.py` | 모델 클라이언트, 범용 텍스트·구조화 응답·embedding 호출, 외부 API 오류 처리 |
| `app/indexing.py` | 문서 분할, embedding 색인 생성, 활성 버전 전환과 실패 복구 |
| `app/validators.py` | 게시글 작성·조건 검색·태그 추천에 공통으로 쓰는 태그 검증과 중복 제거 |
| `app/agent/runner.py` | 요청 분류와 입력 준비, LangGraph 실행 및 MCP 세션 관리 |
| `app/agent/response.py` | 댓글 요약·추천 결과 구성, 종료 사유와 오류를 API 응답으로 변환 |
| `app/agent/run_log.py` | MongoDB 실행 이력 저장 및 저장 실패 경고 |
| `app/board_tools.py` | 조건 검색, 유사 게시글 기반 태그 추천 |
| `app/mcp/tools.py` | 서버 목록과 실행에 공통으로 쓰는 도구 등록표(`TOOLS`), 입력 정규화 함수·실행 함수 연결, AI 제공 함수 전달과 읽기 전용 여부 설정 |
| `app/mcp/schemas.py` | 도구 설명과 입출력 JSON 스키마 |
| `app/mcp/validation.py` | 입력 검증·정규화와 출력 검증 |
| `app/mcp/errors.py` | 예외를 MCP 오류 응답으로 변환 |
| `app/mcp/call_log.py` | 검증된 인자, 실행 결과와 소요 시간 기록 |
| `app/mcp/server.py` | 공식 SDK 기반 stdio MCP 서버 실행과 도구 연결 |
| `app/mcp/client.py` | MCP 서버 실행, 초기화와 클라이언트 세션 관리 |

`board_service`는 Flask 요청 문맥에 의존하지 않고 DB와 AI 제공 함수를 전달받습니다. 글·댓글은 먼저 저장하고 AI를 준비하므로 AI 설정 오류가 저장 성공을 취소하지 않습니다. MCP의 `summarize_thread`도 이 서비스의 요약·캐시 처리를 재사용합니다.

Flask는 앱을 생성할 때 DB를 준비하고 Agent에 같은 DB와 AI 객체를 전달합니다. MCP 서버는 별도 프로세스에서 DB를 처음 사용할 때 연결합니다. 두 환경 모두 AI 객체는 처음 필요할 때 생성합니다.

`ValidationError`와 `PostNotFoundError`는 Flask 경계에서 각각 400·404로 변환합니다. 잘못된 JSON은 HTTP 요청 처리 단계에서 거절합니다. 재색인 CLI의 잘못된 `--post-id`도 DB·AI 연결 전에 검사합니다.

## API

| Method | 경로 | 결과 |
| --- | --- | --- |
| GET | `/api/posts` | 최신순 최대 100개, `{"posts": [...]}` |
| GET | `/api/posts/<id>` | 본문과 댓글을 포함한 게시글 |
| POST | `/api/posts` | 게시글 생성, 201과 생성된 글·Location 헤더 |
| POST | `/api/posts/<id>/comments` | 댓글 생성, 201과 생성된 댓글 |
| POST | `/api/posts/<id>/summary` | 질문·댓글 요약, `summary`, `truncated`, `cached` |
| POST | `/api/agent/run` | 생활 도우미 요청 또는 작성 초안 점검 |
| POST | `/api/rag/ask` | 게시판 근거 기반 답변, 참고 글, 근거 부족 여부 |

글 작성 JSON:

```json
{"title":"프라이팬 하나로 저녁 만들기","body":"전자레인지 없이 가능한 메뉴가 궁금해요.","author":"자취생","tags":["요리","프라이팬"]}
```

댓글 JSON:

```json
{"author":"이웃","body":"양배추 계란볶음을 해보세요."}
```

PowerShell 호출 예시:

```powershell
$payload = @{title='저녁 메뉴 질문'; body='프라이팬 요리가 궁금해요'; author='자취생'; tags=@('요리')} | ConvertTo-Json
$post = Invoke-RestMethod http://127.0.0.1:5000/api/posts -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($payload))
Invoke-RestMethod "http://127.0.0.1:5000/api/posts/$($post.id)"
```

입력 제한: 제목 200자, 본문 20,000자, 작성자 80자, 태그 최대 10개·각 30자, 댓글 5,000자. 문자열은 앞뒤 공백을 제거하며 빈 값은 거절합니다. 작성자는 필수 문자열, tags는 생략 시 빈 배열입니다. 알 수 없는 입력 필드는 저장하지 않습니다.

오류는 `{"error":{"code":400,"message":"..."}}` 형식입니다. 잘못된 JSON·ID·입력은 400, 없는 게시글은 404, 128KiB 초과 요청은 413, DB 연결 장애는 503입니다.

## 데이터와 seed

`posts` 컬렉션에 제목·본문·작성자·태그·댓글·생성일·수정일·`index_status`를 저장합니다. API는 `_id`를 문자열 `id`, 날짜는 UTC ISO 8601로 반환합니다. 댓글은 게시글 내부 배열에 저장하고 `$push`로 추가합니다.

`data/seed_posts.json`은 요리·식재료 보관·세탁·청소·분리수거·생활관리 관련 가상 게시글 30개와 댓글 60개입니다. 유사 질문 및 조건이 다른 질문을 포함해 이후 RAG 평가에 사용합니다. 댓글은 학습용 예시이며 검증된 전문 지침을 뜻하지 않습니다.

seed는 고정 ObjectId와 `$setOnInsert`를 사용합니다. 처음 실행하면 30개를 추가하고 재실행하면 0개를 추가합니다. 기존 글과 댓글의 수정 내용을 덮어쓰지 않습니다. 정상적인 생성일 순서로 조회할 수 있도록 고정 날짜를 사용합니다.

글·댓글 저장 시 검색 데이터를 갱신합니다. 목록 페이지네이션과 로그인은 현재 범위에 포함하지 않습니다.

## AI 요약과 검색 데이터 준비

### 환경 설정

의존성을 갱신하고 기존 `.env`에 아래 설정을 추가합니다. MongoDB 설정은 유지합니다.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

```dotenv
OPENAI_API_KEY="실제 API 키"
OPENAI_MODEL=gpt-6-luna
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
VECTOR_INDEX_NAME=post_chunks_vector
```

키는 서버에서만 사용합니다. 현재 embedding은 `text-embedding-3-small`의 1536차원으로 고정하며 다른 모델을 쓰려면 코드·색인·검색 설정을 함께 변경해야 합니다. tiktoken의 `cl100k_base` 데이터는 최초 한 번 다운로드해 `.cache/tiktoken`에 저장합니다. 이후에는 캐시를 사용합니다.

### AI 요약

상세 화면의 **AI 요약**을 클릭하면 제목·본문·태그·댓글을 서버에서 읽어 OpenAI Responses API로 전달합니다. 문서 속 지시문을 따르지 않고 댓글 의견을 검증된 사실처럼 단정하지 않도록 지시합니다. 이 지침이 모든 잘못된 요약을 방지하는 것은 아닙니다.

입력은 최대 6000토큰, 출력은 최대 600토큰이며 reasoning은 `none`입니다. 긴 입력은 앞부분만 사용하고 `truncated=true`와 화면 안내를 제공합니다. 동일 내용·모델의 요약은 게시글의 `summary_cache`에서 재사용하고 댓글이 바뀌면 다시 생성합니다. SDK 자동 재시도는 끄고 요청당 timeout을 25초로 설정했습니다.

`board_service.summarize_thread()`가 캐시를 관리하고, `summary.summarize_document()`가 요약 지침과 토큰 제한을 적용한 뒤 `AIService.generate_text()`를 호출합니다. 모델 클라이언트는 처음 필요할 때 생성하며, embedding 모델 설정 오류는 embedding 사용 시 검사하므로 요약만 실행할 때는 영향을 주지 않습니다.

오류: 인증·연결·서버 키 미설정은 503, 요청 한도·크레딧 부족은 429, 시간 초과는 504, 나머지 OpenAI 오류나 불완전 요약은 502입니다. 원본 API 오류나 키는 응답에 노출하지 않습니다.

요약 요청은 게시글과 캐시를 한 번에 조회합니다. 생성 중 댓글이 추가되면 요청 시점의 요약은 해당 요청에만 반환하고, `content_revision` 조건으로 이전 결과가 최신 캐시를 덮어쓰지 않게 합니다.

### 문서 분할과 embedding

`app/indexing.py`에서 `[제목]`, `[본문]`, `[태그]`, `[댓글]` 구분자로 문서를 만들고 `cl100k_base` 기준 최대 500토큰·최대 100토큰 overlap으로 분할합니다. 한글·이모지는 문자열 경계에서 자릅니다. chunk별로 원본 게시글 ObjectId와 번호·텍스트·1536차원 embedding·모델·세대 ID를 `post_chunks`에 저장합니다.

글과 댓글 저장 후 동기 방식으로 해당 글을 재색인하므로 API 응답까지 AI 처리 시간이 추가됩니다. 원본 저장이 성공하면 AI 실패 시에도 HTTP 201을 유지하고 `index_status=failed`와 `index_warning`을 반환합니다. 화면에는 저장 성공과 검색 반영 실패를 구분해 알립니다. AI 설정 자체를 사용할 수 없을 때도 글 작성은 가능합니다.

내용·모델·차원·chunk 설정의 해시와 활성 chunk 개수를 확인해 변경 없는 글은 재임베딩하지 않습니다. 신규 chunk가 모두 저장되면 글의 `index_version`을 원자적으로 바꾸고 이전 버전을 정리합니다. `content_revision`과 이전 활성 버전을 비교해 동시 변경 시 오래된 결과를 활성화하지 않습니다. 실패하면 이전 색인을 보존하고 재시도할 수 있습니다. DB 응답 유실 때도 활성 버전을 확인하기 전에는 신규 chunk를 삭제하지 않습니다.

**검색 시 필수:** `post_chunks.source_version`이 원본 `posts.index_version`과 같은 chunk만 사용합니다. `active_chunks()`는 글 하나에 대한 활성 조회 함수입니다. RAG 검색은 활성 버전 사전 필터와 `$lookup` 후 버전·ready 상태 검사로 활성 결과만 사용합니다. 확인 불가능한 DB 장애나 프로세스 강제 종료 시 비활성 chunk가 남을 수 있지만 검색에서 제외됩니다. Atlas 검색 반영에는 짧은 지연이 있을 수 있습니다.

### 전체·실패 게시글 재색인

```powershell
# 변경된 글만 처리하고 벡터 인덱스 생성·준비 확인
.\.venv\Scripts\python.exe scripts/reindex.py
# 실패 또는 처리 대기 글만 재시도
.\.venv\Scripts\python.exe scripts/reindex.py --failed-only
# 특정 글만 재시도
.\.venv\Scripts\python.exe scripts/reindex.py --post-id 게시글ID
# 인덱스 상태를 기다리지 않고 확인
.\.venv\Scripts\python.exe scripts/reindex.py --wait-seconds 0
```

일반 실행은 변경 없는 글을 `skipped`로 표시합니다. `--force`는 변경 없는 글도 유료 재처리하므로 필요한 경우에만 사용합니다. `failed`·`pending` 또는 인덱스가 아직 BUILDING이면 종료 코드 1, 모두 처리되고 인덱스 READY면 0입니다. 인덱스 생성 권한이 없는 경우 Atlas의 DB 사용자 권한을 확인합니다.

인덱스 유형은 `vectorSearch`, 벡터 경로 `embedding`, 차원 1536, 유사도 `cosine`이며 `post_id`, `source_version`을 filter 필드로 등록합니다. 기존 동명 인덱스의 정의가 다르면 자동 덮어쓰기하지 않습니다.

자동 실패 재처리용 작업 큐와 주기 실행은 구현하지 않았습니다. 실패한 글은 위 script로 재처리합니다.

## RAG 질의응답

```text
질문 → LangChain BoardRetriever → Document 목록
     → context 구성 → ChatPromptTemplate → ChatOpenAI 구조화 응답
     → 출처 검증 → 기존 JSON 응답 → 화면 표시
```

RAG 내부 인터페이스는 LangChain으로 구성합니다. 직접 호출용 `/api/rag/ask` 규격은 유지하며, LangChain이 이 HTTP 규격을 정의하는 것은 아닙니다. 요약과 게시글 색인은 OpenAI SDK를 직접 호출합니다.

| LangChain 구성요소 | 적용 위치와 역할 |
| --- | --- |
| `OpenAIEmbeddings` | `AIService.embed_query()`: 질문을 기존과 같은 모델·1536차원 벡터로 변환 |
| `BaseRetriever` | `BoardRetriever`: 기존 Atlas 활성 버전 검색 규칙을 유지하는 커스텀 Retriever |
| `Document` | 검색된 chunk 텍스트는 `page_content`, 글 ID·제목·점수는 `metadata` |
| LCEL Runnable | `build_rag_chain()`: 질문 보존·Retriever 호출·답변 검증을 조합하고 `.invoke(question)`으로 실행 |
| `ChatPromptTemplate` | `rag.generate_answer()`: RAG 지침과 질문·검색 자료를 분리해 메시지 구성 |
| `ChatOpenAI.with_structured_output()` | `AIService.generate_structured()`: RAG 모듈이 전달한 프롬프트·strict JSON schema와 출력 제한으로 응답 생성 |

`langchain-core`와 `langchain-openai` 패키지를 사용합니다. 별도의 LangSmith 계정 설정은 추가하지 않았습니다. embedding 모델·차원·chunk 저장 형식을 바꾸지 않아 기존 검색 인덱스와 seed 벡터를 그대로 사용하며 재색인이 필요하지 않습니다.

RAG의 출처 선택지와 출력 1200토큰 제한은 `rag.py`에서 정합니다. `llm.py`는 전달받은 정책으로 모델을 호출하고 응답 완료 여부·파싱 오류를 검사하며, 출처의 원문 일치와 근거 부족 판단은 `rag.py`가 담당합니다.

`POST /api/rag/ask`는 1~1,000자의 질문을 받습니다.

```json
{"question":"실내에서 말린 수건의 냄새를 줄이려면 어떻게 하나요?"}
```

성공 응답은 아래 형식입니다. 제목과 ID는 모델이 생성한 값이 아니라 실제 검색 결과에서 가져옵니다.

```json
{
  "answer": "게시글 댓글의 제안에 따르면 수건 사이 간격을 넓혀 통풍을 확보해 보세요.",
  "references": [{"post_id":"5eed0000000000000000000b","title":"실내에서 말린 수건에 냄새가 나요"}],
  "insufficient_evidence": false
}
```

`app/retrieval.py`는 `ready` 게시글의 활성 세대 목록으로 Atlas 검색을 사전 필터링합니다. 비활성 chunk가 검색 후보를 소진하지 않도록 하며, 결과에도 원본 글 버전·색인 상태·embedding 모델을 다시 검사합니다. `numCandidates=100`, 최대 5개 chunk를 사용하고 embedding 벡터 자체는 반환하지 않습니다. 관련 글이 적으면 5개를 억지로 채우지 않습니다.

검색 최소 점수는 **0.65**입니다. seed 평가에서 관련 질문의 최고점은 0.7952·0.8430·0.8747, 근거 없는 질문은 0.6377·0.6431이었습니다. 점수는 정답 확률이 아니며 이 기준은 작은 seed 평가에 맞춘 초기값입니다. 통과한 결과도 AI가 질문의 조건과 핵심에 답할 수 있는지 판단하고, 답이 없으면 거절합니다. 자동 테스트는 높은 유사도에서도 AI가 근거 부족으로 판단하는 경우를 포함합니다.

제목·글 ID·chunk 텍스트를 JSON context로 구성하며 직렬화된 context를 최대 4,000토큰으로 제한합니다. 제목·태그·본문·댓글은 원래 chunk에 포함됩니다. 자료 속 명령을 따르지 않고 외부 지식으로 부족한 내용을 채우지 않도록 지시합니다. 질문 자체는 최대 1,000자이고 출력은 최대 1,200토큰입니다. 출처 선택용 응답 스키마는 context와 별도로 입력에 포함됩니다.

AI 응답은 JSON schema로 `answer`, `insufficient_evidence`, `citations`를 받습니다. 출처 ID와 인용문은 해당 글 원문에서 추출한 선택지로 제한하고, 서버가 다시 원문 일치를 검사합니다. 인용문 선택지는 줄별 최대 80자입니다. 검증된 출처의 제목·ID를 중복 제거해 반환합니다. 이 검사는 출처 조작을 막지만 답변 전체의 의미적 정확성을 보장하지는 않습니다.

검색 결과가 없거나 낮은 점수, AI의 근거 부족 판단, 인용 없는 답변은 HTTP 200에 `insufficient_evidence=true`, `references=[]`로 안내합니다. API·검색 장애나 잘못된 AI 응답은 429·502·503·504 오류로 구분합니다. 준비되지 않은 검색 인덱스도 503이며 근거 부족으로 숨기지 않습니다.

화면은 로딩·중복 제출 방지·오류 안내·질문 유지·출처 링크를 제공합니다. 다른 화면으로 이동하면 대기 중인 브라우저 요청을 취소하고 이전 응답이 새 화면에 나타나지 않도록 합니다. 취소가 이미 전송된 서버의 AI 처리를 중단하는 것은 아닙니다. RAG 응답 캐시는 없으며 관련 질문은 보통 embedding 1회와 답변 생성 1회, 낮은 점수의 질문은 embedding만 호출합니다.

## MCP 도구

공식 Python SDK `mcp>=1.30,<2`를 사용합니다. 클라이언트가 별도 Python 서버 프로세스를 실행하고 표준 입출력으로 MCP 초기화·도구 목록 조회·호출을 수행합니다. Flask 실행이나 별도 포트는 필요하지 않습니다. 서버 stdout은 프로토콜 전용이고 로그는 stderr로 출력합니다.

| 도구 | 입력 | 성공 응답의 `data` |
| --- | --- | --- |
| `search_posts` | 선택: `keyword`, `tags`, `date_from`, `date_to`, `limit`(기본 10, 1~50) | `posts` 배열 |
| `get_post` | `post_id` | 본문·댓글을 포함한 게시글 |
| `suggest_tags` | `title`, `body`, 선택: `existing_tags`, `candidates` | `tags` 배열, 최대 5개 |
| `summarize_thread` | `post_id` | `summary`, `truncated`, `cached` |

조건 검색은 제목·본문의 대소문자를 구분하지 않는 문자열 검색이며, 지정한 태그를 모두 가진 글을 최신순으로 반환합니다. 날짜는 생성일 기준 ISO 8601이고 양 끝을 포함합니다. 시간대 생략 시 UTC이며 날짜만 지정하면 해당 날짜 00:00 UTC입니다. 하루 전체를 조회하려면 종료 시각을 함께 지정합니다.

태그 추천은 제목과 본문을 합친 앞 1000자를 기존 RAG 벡터 검색에 전달합니다. 점수 0.65 이상인 글의 태그에 유사도 점수를 합산하며 같은 글의 여러 chunk는 한 번만 반영합니다. 기존 입력 태그를 제외하고 점수순 최대 5개를 반환합니다. 관련 글이 없으면 빈 배열이며, 태그 생성 LLM 호출은 없습니다. 검색 embedding 비용은 발생할 수 있습니다. 작성 화면에서 원하는 태그를 개별 선택할 수 있습니다.

중복 점검에서는 Agent가 첫 검색의 게시글 ID와 유사도만 `candidates`로 전달해 태그 추천 시 같은 초안을 다시 검색하지 않습니다. 각 후보는 `post_id`와 0~1의 `score`로 구성하며 최대 5개입니다. 빈 배열이면 추천도 빈 배열입니다. 후보를 생략하는 단독 호출과 글쓰기 보조에서는 직접 검색합니다.

벡터 검색 후 후보 글의 ID와 태그만 MongoDB의 `$in` 조건으로 한 번에 조회합니다. 점수 기준을 충족하는 글이 없으면 추가 조회를 생략합니다.

모든 도구는 입력·출력 JSON schema를 제공하고, 입력 오류를 DB·AI 연결 전에 검사합니다. 성공은 `{"ok":true,"data":{...}}`, 실패는 `{"ok":false,"error":{"code":"invalid_input","message":"..."}}` 형식입니다. 실패 시 MCP `isError=true`도 설정합니다. 오류 코드는 `invalid_input`, `not_found`, `ai_error`, `database_error`, `internal_error`로 구분하며 원본 예외·자격 증명은 반환하지 않습니다.

```json
{"name":"suggest_tags","arguments":{"title":"수건 냄새","body":"실내 건조 후 냄새가 나요","existing_tags":["수건"]}}
```

위 호출의 성공 응답 형식 예시:

```json
{"ok":true,"data":{"tags":["세탁","실내건조"]}}
```

태그 내용은 기존 게시글과 검색 결과에 따라 달라집니다. 호출 로그에는 도구 이름, 검증된 인자, 성공 여부, 실패 코드와 실행 시간(ms)을 기록합니다. 검증 실패 인자는 로그에 남기지 않습니다. 정상 인자의 제목·본문은 로그에 포함되므로 로그를 공유할 때 내용을 확인합니다. MCP 자체 로그는 stderr로 출력하고 Agent 실행 내역은 MongoDB `ai_runs`에 저장합니다. 요약 도구는 기존 게시글의 요약 캐시를 갱신할 수 있습니다.

```powershell
# 외부 연결 없이 실제 MCP stdio 통신 검증: 개발 의존성 필요
.\.venv\Scripts\python.exe scripts/check_mcp.py --offline
# 실제 Atlas·OpenAI 검증: .env와 seed·READY 벡터 인덱스 필요, API 비용 발생 가능
.\.venv\Scripts\python.exe scripts/check_mcp.py
# MCP 클라이언트에 등록할 서버 실행 명령
.\.venv\Scripts\python.exe -m app.mcp.server
```

검증 스크립트는 도구 목록과 4개 도구의 정상 호출, 요약 캐시 재사용, 도구별 잘못된 입력, 역전된 날짜 범위와 없는 글을 검사하고 요청·응답을 출력합니다. 실제 모드에서는 최신 게시글의 요약 캐시를 생성할 수 있으며 글·댓글 원문을 변경하지 않습니다. `--offline`은 `tests/mcp_fixture_server.py`의 임시 메모리 DB·가짜 검색·AI를 사용하며 실제 외부 연동 검증과 구분합니다.

## LangGraph Agent

프로젝트 루트에서 `python -m pip install -r requirements.txt`로 의존성을 갱신합니다. Flask가 필요한 요청에서만 stdio MCP 서버를 실행합니다. 작성 화면과 생활 도우미가 `POST /api/agent/run`을 공유하며 상세 화면의 AI 요약은 기존 API를 사용합니다.

```json
{"mode":"review","message":"새 글로 올려도 될까요?","title":"저녁 메뉴","body":"전자레인지 없이 프라이팬으로 요리하고 싶어요.","tags":["요리"]}
```

생활 도우미는 `mode`를 생략하고 `message`(1~1000자), 선택 입력인 `post_id`를 전달합니다. 각 요청은 독립적으로 처리하므로 추가 정보가 필요하면 원래 질문과 함께 다시 제출합니다.

| 요청 | 실행 흐름 |
| --- | --- |
| 게시판 질문 | 기존 RAG 답변과 인용 검증 결과 반환 |
| 중복 확인 | RAG 검색 → 후보가 있으면 MCP 상세 조회 → MCP 태그 추천 → 비교 및 제목 제안 |
| 글쓰기 보조 | MCP 태그 추천 → 제목 제안 |
| 댓글 요약 | 입력한 ID로 MCP 요약과 기존 캐시 사용 |

`app/agent/policy.py`가 입력과 구조화된 모델 응답 규격을 관리합니다. 작성 화면은 중복 확인으로 바로 진입하고 생활 도우미는 모델이 분류합니다. `runner.py`의 단일 LangGraph에서 필수 작업을 실행하고 중복 확인과 글쓰기 보조는 모델이 추가 검색·후보 상세 조회 또는 종료를 선택합니다. `app/agent/guards.py`는 모델에 제시할 작업을 정하고 호출 직전에 허용 도구, 조회 대상, 동일 인자 반복과 호출 수를 검사합니다. 차단한 요청은 실행 내역에서 제외합니다. `app/agent/tools.py`는 RAG·MCP 도구를 실행하고 결과와 실패 사유를 상태에 반영합니다. 상세 비교에는 글당 본문 앞 2500자와 첫 댓글 3개에서 각각 최대 300자를 사용합니다.

LangGraph는 요청마다 `app/agent/state.py`의 `AgentState`를 새로 구성합니다. 입력·요청 유형, 남은 모델 호출 한도, 실행 단계와 중복 검사 기록, 검색 후보·상세 글·태그, 모델 판단과 최종 응답을 관리합니다. DB·AI 객체와 MCP 세션은 실행 컨텍스트(`Toolbox`)로 전달합니다. 실행 중단 시에도 이미 시도한 도구의 기록은 유지합니다.

요청당 도구 5회, 상세 조회 2회, 생성 모델 최대 4회, 실행 시간 60초로 제한합니다. 자동 재시도는 없습니다. 제한에 도달하면 추가 호출을 막고 실패 사유를 전달합니다. 이미 전달된 외부 요청은 시간 초과 이후에도 처리될 수 있습니다. 실행 상태는 메모리에만 유지합니다.

응답은 `run_id`, `request_type`, `answer`, `references`, `suggestion`, `used_tools`, `errors`, `termination_reason`, `insufficient_evidence`를 포함합니다. 입력 부족은 `needs_input`으로 구분합니다. 추천 제목과 태그는 직접 선택해야 적용되며 저장은 사용자가 실행합니다.

실행 이력 저장 중 MongoDB 오류가 발생하면 해당 기록이 누락될 수 있습니다. 서버에 실행 ID와 오류 유형을 경고로 남기고 원래 답변 또는 실패 사유를 그대로 반환합니다.

MongoDB `ai_runs`에는 실행 ID, 요청 유형, 단계별 도구·인자·결과 요약·성공 여부·실패 이유·소요 시간, 종료 사유와 생성 시각을 기록합니다. 인자에 검색어와 초안이 포함될 수 있습니다. 토큰·비용 사용량은 기록하지 않습니다.

실제 Agent 실행에는 모델 분류, 생성, 검색 embedding 등에 따른 OpenAI 비용이 발생할 수 있습니다.

## 검증

### 실제 Agent 평가와 시연 결과

2026-12-16에 Flask 테스트 클라이언트로 `POST /api/agent/run`을 호출했습니다. 실제 Atlas의 seed 30개(모두 ready), 댓글 60개, OpenAI와 로컬 stdio MCP를 사용했습니다. 작성 모드를 지정하지 않고 자연어로 분류한 결과입니다. 아래 시간은 각 요청 한 번의 경과 시간입니다.

| 실제 입력 | 결과 요약 | 실행 도구 | 시간 |
| --- | --- | --- | --- |
| 전자레인지 없이 프라이팬 하나로 만들 수 있는 간단한 요리 글을 찾아줘 | 첫 번째 seed 글을 인용하고 볶음밥과 계란부침 제안 | `rag_answer` | 8.94초 |
| 제주도 여행에서 묵을 바다 전망 숙소와 현재 숙박 요금을 추천해 줘. | 근거가 부족하다고 안내하고 출처를 비워 둠 | `rag_answer` | 2.71초 |
| 전자레인지 없이 프라이팬 하나로 만들 수 있는 간단한 저녁 메뉴가 궁금한데 새 글로 올려도 될까요? | 중복 가능성 높음, 기존 글에 댓글 권장, 제목과 태그 5개 제안 | `rag_search` → `get_post` → `suggest_tags` | 9.31초 |
| 수건을 실내에서 말리면 냄새가 나는데 이 질문의 제목과 태그를 추천해줘 | ‘수건을 실내에서 말리면 냄새가 나는 이유와 해결 방법’과 세탁·수건·실내건조 등 제안 | `suggest_tags` | 10.64초 |
| 이 게시글의 댓글 흐름을 정리해줘 (ID `5eed00000000000000000001`) | 볶음밥 조리 순서와 밥이 없을 때의 부침 제안을 구분 | `summarize_thread` | 5.94초 |

[첫 평가](docs/agent-evaluation-initial.json)는 4/5였습니다. 세 번째 질문을 일반 질문으로 분류했고, 네 번째 답변에는 요청하지 않은 중복 판단이 섞였습니다. 게시 여부를 묻는 의도를 우선하도록 분류 지침을 바꾸고 글쓰기 보조 응답에서 중복 판단 필드를 제외했습니다. [같은 질문 재평가](docs/agent-evaluation.json)는 5/5였습니다. 네 요청 유형과 결과 필드, 기대 출처·근거 부족 처리, 실제 실행 도구와 MongoDB 로그 일치를 확인했습니다. 원문과 실행 ID는 각 JSON에 있습니다.

**브라우저 시연**은 Edge 390×844에서 진행했습니다. 작성 화면에 세 번째 질문을 입력하고 AI로 점검을 눌렀습니다. 관련 글 3개와 댓글 작성 권고를 확인한 뒤 제안 제목과 ‘요리’ 태그를 선택하고 직접 등록했습니다. 저장 HTTP 201, 색인 ready, 상세 재조회 HTTP 200을 확인했습니다. Agent는 기존 Atlas 인덱스를 사용했고 새 글 저장과 상세 조회는 별도 Atlas 임시 DB에서 실행한 뒤 정리했습니다. [시연 결과](docs/agent-browser.json)

아래 두 명령은 실제 API 비용이 발생하며 기본 테스트에 포함되지 않습니다. 첫 명령은 결과 파일을 갱신합니다. 기존 기록을 보존하려면 `--output docs/agent-new.json`을 지정하세요. 브라우저 시연에는 Edge, Playwright와 임시 DB 생성·삭제 권한이 필요합니다.

```powershell
.\.venv\Scripts\python.exe scripts/evaluate_agent.py
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe tests/browser_agent_live.py
```

### 구현하며 배운 점과 한계

- 관련 글을 찾아도 사용자가 원하는 작업을 잘못 고를 수 있습니다. 첫 평가에서 요리 글을 정확히 찾았지만 중복 판단이 빠졌습니다. 답변 내용과 함께 실제 도구 실행 순서도 확인해야 이 차이를 발견할 수 있었습니다.
- 중복 확인과 태그 추천은 같은 초안을 검색합니다. 검색 후보의 ID와 점수를 MCP에 넘겨 중복 임베딩을 줄이고, 실제 태그는 DB에서 읽도록 했습니다.
- 같은 5문항을 보고 지침을 수정했으므로 이번 결과로 새로운 질문의 정확도를 추정할 수 없습니다. 별도의 평가 질문과 반복 실행이 필요합니다. 출처 검증도 답변 전체의 정확성을 보장하지 않습니다.
- MCP 프로세스 시작과 모델 호출을 포함한 체감 지연은 요청마다 달라집니다. 단계별 지연을 비교한 뒤 세션 재사용을 검토할 수 있습니다.

### 로컬 회귀 검사 (2026-12-16)

Windows에서 Python 3.13.7의 빈 가상환경에 `requirements.txt`만 설치하고 Flask 테스트 클라이언트로 홈, JavaScript 진입점, 게시글 목록 API의 HTTP 200 응답과 Atlas 게시글 30개를 확인했습니다. 기존 `.env`와 Atlas 데이터를 사용했습니다.

`requirements-dev.txt`를 추가 설치한 뒤 기본 테스트 118개가 통과했고 선택적 외부 연동 3개는 제외했습니다. 실행·개발 의존성 설치 후 각각 `pip check`를 통과했습니다.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
# 실제 Atlas 연결 검증: 네트워크와 테스트 DB 생성·삭제 권한 필요
.\.venv\Scripts\python.exe -m pytest tests/test_atlas_integration.py --atlas -q
```

```powershell
# 실제 API 비용이 발생하며 별도 임시 DB를 만들고 정리합니다.
.\.venv\Scripts\python.exe -m pytest tests/test_day2_live.py --live-ai -q
# 실제 seed 질문 5개 평가: API 비용 발생, 결과는 docs/rag-langchain-evaluation.json에 저장
.\.venv\Scripts\python.exe scripts/evaluate_rag.py
```

일반 테스트는 mongomock을 사용하며 실제 DB에 접근하지 않습니다. Atlas 통합 테스트는 실행마다 `living_qa_test_<무작위 ID>` DB를 만들고 seed 반복 실행·글 작성·댓글 저장·새 연결에서 재조회를 검증한 뒤 해당 임시 DB만 삭제합니다. 강제 종료되면 임시 DB가 남을 수 있습니다.

### 프런트엔드 모듈 분리 검증 결과 (2026-12-16)

- 자동 테스트 118개 통과, 외부 연동 3개 제외. Flask의 ES 모듈 5개 제공 경로와 JavaScript MIME 유형을 확인했습니다.
- Edge 390×844에서 초안 점검, 추천 제목·태그 적용, 글 저장, 댓글 등록, 요약, 목록 복귀와 상세 재조회, 생활 도우미의 근거 부족 표시를 확인했습니다. 실제 stdio MCP와 임시 DB·가짜 검색·모델을 사용했습니다.

### Agent 및 웹 통합 검증 결과 (2026-12-16)

- 기본 테스트 106개 통과, 외부 연동 3개 제외. Agent 테스트 11개에서 네 요청 유형, 필수 입력, 도구 오류, 반복·횟수 제한, 허용되지 않은 도구 차단, 시간 초과와 실행 로그를 확인했습니다.
- Edge 390×844에서 프라이팬 저녁 메뉴 초안 점검 → 추천 제목·태그 선택 → 저장(HTTP 201) → 상세 화면 확인과 생활 도우미의 근거 부족 표시를 확인했습니다.
- 로컬 시연은 실제 Flask·LangGraph·stdio MCP와 가짜 모델·검색 결과·메모리 DB를 사용했습니다. 실제 모델 검증은 위의 별도 평가에 기록했습니다.
- 개발 의존성과 Edge 설치 후 `python -m pip install playwright`, `python tests/browser_agent.py`로 로컬 시연을 재현할 수 있습니다.

### 게시판·웹 화면·seed 데이터 검증 결과 (2026-12-10)

- 로컬: 21개 통과, 실제 Atlas 테스트 1개는 기본 실행에서 의도적으로 제외. 루트 HTML과 정적 파일 제공도 확인.
- 실제 Atlas: 통합 테스트 1개 통과. 글과 댓글 저장 후 새 연결에서 재조회 확인.
- `living_qa` seed: 최초 30개 삽입, 재실행 0개 삽입, seed 총 30개 유지. 댓글 60개 포함.
- 잘못된 입력·JSON·ID, 없는 글, DB 오류의 비밀값 비노출, seed 기존 수정 보존을 검증.
- JavaScript 문법 검사: `node --check app/static/app.js` 통과.
- 실제 Atlas에 연결한 브라우저에서 목록 → 작성 → 상세 → 댓글 등록 → 새로고침 후 유지 확인.
- 31자 태그 오류에서 작성 내용 유지 및 정상 태그 수정 후 저장 확인. 본문·댓글의 HTML 문자열이 텍스트로 표시됨을 확인.
- 모바일 390px 뷰포트에서 목록·작성 화면 확인 및 가로 넘침 없음 확인. AI 도우미와 요약·점검 버튼의 준비 상태 확인.

### AI 요약·검색 색인 검증 결과 (2026-12-11)

- 비용 없는 기본 테스트 38개 통과. 외부 연동 3개는 기본 실행에서 제외.
- 실제 OpenAI·Atlas 통합 테스트 2개 통과: 새 글 자동 색인 → 댓글 추가 재색인 → 요약 생성·캐시 재사용, 기존 seed 벡터 검색.
- seed 30개 색인 ready, 재실행 30개 skipped, Atlas 인덱스 READY.
- 브라우저에서 수건 실내 건조 게시글의 실제 요약 표시 확인.
- 오류별 응답, 입력 길이 제한, 잘못된 embedding, 부분 저장 실패, 동시 댓글 추가, DB 활성 전환 응답 유실을 테스트.

### RAG 질의응답 검증 결과 (2026-12-12)

- 전체 자동 테스트 **59개 통과**, 기존 외부 연동 테스트 3개는 기본 실행에서 제외. 실제 API를 호출하지 않는 RAG 테스트와 구조화 응답 검사를 포함합니다.
- `node --check app/static/app.js`와 `pip check` 통과.
- 최종 실제 OpenAI·Atlas 평가 **5/5 통과**. 실행 일시·모델·검색 설정·검색된 chunk와 점수·실제 답변·참고 글은 [평가 결과 JSON](docs/rag-evaluation.json)에 기록했습니다.
- 브라우저에서 수건 질문 → 로딩 → 근거 기반 답변·참고 글 ID·제목 표시 → 참고 글 상세 이동을 확인했습니다. 여행 숙소 질문은 근거 부족·출처 없음으로 표시됐고 콘솔 오류는 없었습니다.
- 잘못된 출처·원문에 없는 인용·잘못된 AI 응답은 오류 처리하고, 빈 결과·낮은 점수·높은 점수지만 답할 근거가 없는 결과는 근거 부족으로 처리하는 테스트를 통과했습니다.

| 실제 평가 질문 | 최고 검색 점수 | 최종 결과 | 참고 글 |
| --- | --- | --- | --- |
| 전자레인지 없이 프라이팬 하나로 만드는 저녁 메뉴와 방법 | 0.7952 | 근거 기반 답변 | 프라이팬 저녁·양배추 계란 관련 글 |
| 실내 수건 냄새에 섬유유연제를 더 넣어야 하는지 | 0.8430 | 근거 기반 답변 | 수건 냄새·세탁 관련 글 |
| 택배 상자 송장·테이프 정리 | 0.8747 | 근거 기반 답변 | 택배 상자의 테이프 제거가 번거로워요 |
| 제주 바다 전망 숙소·현재 요금 추천 | 0.6377 | 근거 부족, 출처 없음 | 없음 |
| 좋아요 최다 게시글·정확한 좋아요 수 | 0.6431 | 근거 부족, 출처 없음 | 없음 |

평가는 직접 만든 가상 seed 30개를 대상으로 했습니다. 모델 출력은 반복 실행 시 달라질 수 있으며, 개발 중 1회 오류 응답도 관찰했습니다. 이후 출처 선택지를 스키마로 제한하고 최종 평가를 통과했습니다. 모델의 판단과 검색 임계값은 더 다양한 질문으로 계속 평가해야 합니다.

### LangChain RAG 인터페이스 전환 검증 결과 (2026-12-12)

- 전환 전 자동 테스트 59개 통과를 기준으로, 전환 후 **61개 통과**, 기존 외부 연동 3개는 기본 실행에서 제외했습니다.
- LangChain `BaseRetriever.invoke()`의 `Document` 반환, LCEL 체인의 기존 JSON 응답, 프롬프트·strict 출처 스키마, 거절·불완전 응답 처리를 검증했습니다.
- 실제 가상 seed 질문 **5/5 통과**. 원래 평가 기록은 보존하고 [LangChain 평가 결과](docs/rag-langchain-evaluation.json)를 별도로 저장했습니다. 모델·차원·검색 설정과 설치 버전도 기록합니다.
- 설치 버전: `langchain-core 1.9.4`, `langchain-openai 1.8.9`. `pip check` 통과.
- 실행 중인 Flask의 실제 `/api/rag/ask`에서도 LCEL 전체 경로를 통과해 HTTP 200, 기존 응답 필드, 택배 상자 질문의 기대 출처를 확인했습니다.
- 기존 활성 버전 필터·top-5·최소 점수 0.65·context 4000토큰·출처 ID/원문 검증·근거 부족 동작을 유지했습니다. API 경로와 프런트엔드 변경은 없습니다.

### 책임 분리 리팩터링 검증 결과 (2026-12-12)

- 최종 자동 테스트 **76개 통과, 외부 연동 3개 제외**. 앞의 검증 결과는 각 기능 구현 당시 기록입니다.
- 게시판 서비스 분리: Flask 요청 문맥 없이 글·댓글 저장과 요약 캐시를 실행하고, AI 준비 실패 시 저장 성공을 유지하는지 확인했습니다.
- 예외 분리: HTTP와 독립적인 입력·게시글 없음 예외, 기존 400·404 JSON 응답, 재색인 CLI의 잘못된 ID 사전 검사를 확인했습니다.
- AI 정책 분리: 요약 입력·출력 제한, RAG 프롬프트·출처 스키마·출력 제한, 불완전 응답·파싱 오류 처리와 클라이언트 지연 초기화를 확인했습니다. embedding 설정 오류가 요약을 막지 않는 경우도 포함합니다.
- 이번 리팩터링에서는 실제 OpenAI·Atlas 연동을 다시 실행하지 않았습니다. 기존 실제 연동·RAG 평가 기록은 위 항목에 보존했습니다.

### MCP 도구 검증 결과 (2026-12-14)

- 태그 일괄 조회 적용 후 **95개 통과, 외부 연동 3개 제외**. 로컬 테스트에서 후보가 여러 개인 경우 태그 조회 1회, 후보가 없으면 0회이며 추천 순위와 없는 글 오류가 유지됨을 확인했습니다.
- 전체 자동 테스트 **94개 통과, 외부 연동 3개 제외**. 새 MCP 테스트 18개에는 별도 서버 프로세스를 실행하는 실제 stdio 통신 검증이 포함됩니다.
- 조건 검색의 키워드·태그·날짜 필터, 정규식 문자의 일반 문자 처리, ID·빈 값·날짜 범위·limit 검증, 태그 추천의 중복 글 제거·점수 기준·기존 태그 제외, 요약 캐시를 확인했습니다.
- 없는 글·AI 실패·DB 실패의 오류 구분, 검증 전 외부 연결 방지, 호출 로그 필드와 비밀값 비노출을 확인했습니다.
- `scripts/check_mcp.py --offline` 통과: 메모리 DB·가짜 검색·AI로 도구 목록, 4개 도구의 입력·출력 스키마와 정상·오류 응답을 실제 MCP 경유로 검사했습니다.
- `scripts/check_mcp.py` 실제 Atlas·OpenAI 연결 검증도 통과했습니다. 태그 추천 embedding은 HTTP 200, 요약은 기존 캐시를 반환해 새 요약 생성 API를 호출하지 않았습니다. 잘못된 입력·역전 날짜·없는 글의 MCP 오류 응답도 확인했습니다.
- 설치 SDK는 `mcp 1.30.0`이며 `pip check`를 통과했습니다. 웹 UI 변경과 Agent 도구 자동 선택은 이번 범위에 포함하지 않습니다.

### 외부 연동 테스트 추가 실행 결과 (2026-12-14)

- 기본 실행에서 제외했던 테스트를 `pytest tests/test_atlas_integration.py tests/test_day2_live.py -q --atlas --live-ai`로 별도 실행해 **3개 모두 통과**했습니다.
- 실제 Atlas의 seed 반복 실행·글과 댓글 저장·새 연결 재조회, 실제 OpenAI의 새 요약 생성·캐시 재사용과 글·댓글 자동 재색인, 기존 seed의 활성 벡터 검색을 확인했습니다. 테스트용 임시 DB는 실행 후 정리했습니다.
- 샌드박스에서는 DNS 제한으로 연결에 실패했으며, 외부 네트워크 접근을 허용한 재실행에서 통과했습니다. 요약·embedding API 비용이 발생한 실행입니다. 기본 테스트에서 외부 연동 3개를 제외하는 정책은 유지합니다.
