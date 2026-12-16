# AI 게시판 도우미

크래프톤 정글 학습 게시판과, 그 게시판 데이터를 근거로 답하고 글쓰기를 돕는 AI 도우미.

## 게시판

**Post (게시글)**:
작성자가 제목, 본문, 태그를 붙여 올린 글. 한 번 저장되면 수정되거나 삭제되지 않는다.
_Avoid_: 글, article, thread

**Comment (댓글)**:
하나의 Post에 달린 짧은 글. Post와 마찬가지로 수정되거나 삭제되지 않는다.
_Avoid_: reply, 답글

**Author (작성자)**:
Post나 Comment를 쓸 때 입력하는 임의의 이름 문자열. 계정이 아니며, 같은 문자열이라도 같은 사람이라는 보장은 없다.
_Avoid_: user, member, 사용자 계정

**Tag (태그)**:
Post의 주제를 나타내는 짧은 키워드. 하나의 Post에 여러 개를 붙일 수 있으며, 항상 소문자로 표기한다(`RAG`와 `rag`는 같은 Tag `rag`).
_Avoid_: category, label

## RAG

**RAG Document**:
Post 하나의 제목, Tag, 본문, Comment를 검색용 텍스트로 합친 것. Post와 1:1로 대응한다.
_Avoid_: 문서, 게시글 문서

**Chunk**:
RAG Document를 검색에 알맞은 길이로 나눈 텍스트. 짧은 RAG Document는 나누지 않고 그 자체로 Chunk 하나가 된다. Embedding과 검색의 단위이며, 항상 하나의 Post에 속한다.
_Avoid_: 조각, segment

**RAG Index**:
모든 Chunk와 각 Chunk의 Embedding을 원본 Post와 연결해 모아 둔 것. 질문과 관련된 Chunk를 찾을 때 검색하는 대상이다.
_Avoid_: Vector DB

**Source (참고 게시글)**:
AI 도우미가 답변의 근거로 사용했다고 밝힌 Post. 검색되어 답변 생성에 전달된 Post 중에서만 나올 수 있다. 검색되었더라도 답변에 쓰이지 않은 Post는 Source가 아니다.
_Avoid_: 검색 결과, reference, 출처 글

**Insufficient Evidence (근거 부족)**:
게시판의 Post만으로는 질문에 완전히 답할 수 없는 상태. 관련 Post가 전혀 없는 경우와 일부만 답할 수 있는 경우(부분 근거)를 모두 포함한다. 검색이나 AI 호출이 실패하거나 AI 응답이 잘못된 상황은 근거 부족이 아니다.
_Avoid_: 검색 실패, 답변 없음

## 글쓰기 보조

**Draft (초안)**:
아직 저장하지 않은 Post의 제목과 본문. 제목은 생략할 수 있으며, 저장된 Post가 아니므로 ID가 없다.
_Avoid_: 임시 저장 글

**Similar Post (유사 게시글)**:
Draft와 의미가 가까워 검색된 기존 Post. 유사하다고 해서 중복인 것은 아니다.
_Avoid_: 중복 후보, 중복 글

**Duplicate Post (중복 게시글)**:
Draft와 핵심 질문이 같은 기존 Post. 그 Post에 답이 달렸는지와는 무관하다. 주제가 같아도 묻는 것이 다르면 중복이 아니다. Draft에 핵심 질문이 여러 개이고 그중 일부만 같으면 부분 중복이다.
_Avoid_: 비슷한 글, 관련 글

**Duplicate Assessment (중복 판단)**:
Draft와 실제로 원문을 확인한 Similar Post를 비교해 내린 중복 가능성 결론. 원문을 확인하지 못했으면 판단할 수 없음으로 남기고, 찾지 못했다는 결론도 게시판에 Duplicate Post가 없다는 보장이 아니다.
_Avoid_: 중복 점수, 중복 확률

**Recommendation (추천 행동)**:
Duplicate Assessment를 바탕으로 사용자에게 제안하는 다음 행동. 새 Post 작성, 기존 Post에 Comment 작성, 판단할 수 없을 때의 보류 중 하나다.
_Avoid_: 결론, 판정

## Agent

**Request Type (요청 유형)**:
Agent가 한 번의 요청에서 수행할 작업의 종류. 질문 답변, 중복 확인, 글쓰기 보조, 요약 네 가지이며, 화면 버튼이 직접 정하거나 자유 입력을 분류해 정한다.
_Avoid_: intent, 카테고리

**Agent Run (Agent 실행)**:
요청 하나를 받아 Request Type을 정하고 Tool을 실행해 결과를 돌려주기까지의 한 번의 처리. 실패한 경우를 포함해 고유한 실행 ID를 가진다.
_Avoid_: 세션, 대화

**Tool Trace (사용 Tool 목록)**:
Agent Run에서 실제로 실행하거나 거부한 Tool 호출의 기록을 사용자에게 보여 주는 것. 모델이 말한 내용이 아니라 실제 실행 결과로 만든다.
_Avoid_: 실행 로그, 호출 내역
