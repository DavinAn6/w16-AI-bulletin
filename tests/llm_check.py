"""3장 LLM 기초 확인 및 실험 스크립트.

board-ai 폴더에서 실행:  python -m tests.llm_check
"""
import json
import math

from ai.llm import CHAT_MODEL, EMBED_MODEL, chat, embed


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


print(f"모델: {CHAT_MODEL} / 임베딩: {EMBED_MODEL}\n")

print("① 기본 호출")
msg = chat([{"role": "user", "content": "RAG를 한 문장으로 설명해줘."}])
print(msg.content, "\n")

print("② JSON 출력 (태그 추천)")
msg = chat([
    {"role": "system", "content": '태그 3개를 {"tags": [...]} 형식의 JSON으로만 답하라.'},
    {"role": "user", "content": "제목: 프로세스와 스레드의 문맥 교환 비용 차이"},
], json_mode=True)
print(json.loads(msg.content), "\n")

print("③ hallucination 확인: 모델은 우리 게시판을 모른다")
msg = chat([{"role": "user", "content": "정글 게시판에서 chunk size 질문을 올린 사람의 아이디는?"}])
print(msg.content, "\n→ 실제 정답은 student01 (#25). 모델이 지어내거나 모른다고 하는지 보세요.\n")

print("④ tool calling: 모델은 함수를 실행하지 않고 '호출 요청'만 돌려준다")
tools = [{"type": "function", "function": {
    "name": "get_post", "description": "게시글 ID로 게시글을 조회한다.",
    "parameters": {"type": "object", "properties": {"post_id": {"type": "integer"}}, "required": ["post_id"]}}}]
msg = chat([{"role": "user", "content": "1번 게시글 내용 알려줘"}], tools=tools)
print("content:", msg.content)
for tc in msg.tool_calls or []:
    print("tool_call:", tc.function.name, tc.function.arguments)
print()

print("⑤ 임베딩 코사인 유사도")
words = ["프로세스 문맥 교환 비용", "context switching overhead", "오늘 점심 메뉴 추천"]
vecs = embed(words)
print(f"벡터 차원: {len(vecs[0])}")
for i in range(3):
    for j in range(i + 1, 3):
        print(f"  {words[i]} ↔ {words[j]}: {cosine(vecs[i], vecs[j]):.3f}")
