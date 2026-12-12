"""검색 결과를 근거로 답변을 만든다. 근거가 약하면 LLM을 부르지 않고 거절한다."""

import config
import llm
from rag import retriever

SYSTEM = """너는 학습 게시판 도우미다.
- 아래 [참고] 글에 있는 내용만 근거로 답한다.
- 참고에 없는 내용은 지어내지 말고 "게시판에서 근거를 찾지 못했습니다"라고 답한다.
- 답변 끝에 사용한 참고 번호를 [참고 1] 형식으로 표시한다.
- 한국어로 간결하게 답한다."""

INSUFFICIENT = "게시판에서 이 질문에 답할 만한 근거를 찾지 못했습니다. 다른 키워드로 다시 질문해주세요."
REFUSAL_MARK = "근거를 찾지 못했습니다"


def _is_unsupported(text):
    text = (text or "").strip()
    return REFUSAL_MARK in text or "[참고" not in text


def build_prompt(question, results):
    lines = []
    for i, r in enumerate(results, 1):
        label = "댓글" if r["source_type"] == "comment" else "본문"
        lines.append(f"[참고 {i}] {r['title']} ({label})\n{r['text']}")
    lines.append(f"[질문] {question}")
    return "\n\n".join(lines)


def answer_question(question, *, k=None, min_score=None, embed_fn=None, chat_fn=None):
    min_score = config.MIN_SIMILARITY if min_score is None else min_score
    results = retriever.search(question, k=k, embed_fn=embed_fn)

    if not results or results[0]["score"] < min_score:
        return {
            "answer": INSUFFICIENT,
            "sources": [],
            "mode": "insufficient",
            "max_score": round(results[0]["score"], 4) if results else 0.0,
        }

    prompt = build_prompt(question, results)
    chat_fn = chat_fn or llm.chat
    answer = chat_fn(
        [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
        ],
        max_tokens=800,
    )

    if _is_unsupported(answer):
        return {
            "answer": answer,
            "sources": [],
            "mode": "insufficient",
            "max_score": round(results[0]["score"], 4),
        }

    sources = [
        {
            "post_id": r["post_id"],
            "title": r["title"],
            "score": round(r["score"], 4),
            "source_type": r["source_type"],
            "snippet": r["text"][:120],
        }
        for r in results
    ]
    return {
        "answer": answer,
        "sources": sources,
        "mode": "answer",
        "max_score": round(results[0]["score"], 4),
    }
