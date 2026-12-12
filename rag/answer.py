"""검색 결과를 근거로 답변을 만든다. 근거가 약하면 LLM을 부르지 않고 거절한다."""

import json
import re

import config
import llm
from rag import retriever

SYSTEM = """너는 학습 게시판 도우미다.
- 아래 [참고] 글에 있는 내용만 근거로 답한다.
- 참고에 없는 내용은 지어내지 말고 "게시판에서 근거를 찾지 못했습니다"라고 답한다.
- 답변은 JSON 객체 하나로만 출력한다: {"used_refs": [1, 2], "answer": "..."}
- used_refs에는 실제로 근거로 사용한 참고 번호만 넣는다. 근거가 없으면 [].
- answer는 한국어로 간결하게 쓴다."""

INSUFFICIENT = "게시판에서 이 질문에 답할 만한 근거를 찾지 못했습니다. 다른 키워드로 다시 질문해주세요."
REFUSAL_MARK = "근거를 찾지 못했습니다"


def _strip_fences(text):
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[A-Za-z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _parse_output(raw):
    """(used_refs, answer)를 반환한다. JSON이 아니면 [참고 N] 정규식으로 폴백."""
    text = _strip_fences(raw)

    try:
        data = json.loads(text, strict=False)
    except (json.JSONDecodeError, TypeError):
        data = None

    if isinstance(data, dict):
        used = []
        for n in data.get("used_refs") or []:
            try:
                n = int(n)
            except (TypeError, ValueError):
                continue
            if n not in used:
                used.append(n)
        answer = (data.get("answer") or "").strip() or INSUFFICIENT
        return used, answer

    used = []
    for n in re.findall(r"\[참고\s*(\d+)\]", text):
        n = int(n)
        if n not in used:
            used.append(n)
    return used, text


def build_prompt(question, results):
    lines = []
    for i, r in enumerate(results, 1):
        label = "댓글" if r["source_type"] == "comment" else "본문"
        lines.append(f"[참고 {i}] {r['title']} ({label})\n{r['text']}")
    lines.append(f"[질문] {question}")
    return "\n\n".join(lines)


def _insufficient(answer, max_score):
    return {
        "answer": answer or INSUFFICIENT,
        "sources": [],
        "mode": "insufficient",
        "max_score": max_score,
    }


def answer_question(question, *, k=None, min_score=None, embed_fn=None, chat_fn=None):
    min_score = config.MIN_SIMILARITY if min_score is None else min_score
    results = retriever.search(question, k=k, embed_fn=embed_fn)
    max_score = round(results[0]["score"], 4) if results else 0.0

    if not results or results[0]["score"] < min_score:
        return _insufficient(INSUFFICIENT, max_score)

    prompt = build_prompt(question, results)
    chat_fn = chat_fn or llm.chat
    raw = chat_fn(
        [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
        ],
        max_tokens=800,
    )

    used, answer = _parse_output(raw)

    if not used or REFUSAL_MARK in answer:
        return _insufficient(answer, max_score)

    sources = []
    for n in used:
        if 1 <= n <= len(results):
            r = results[n - 1]
            sources.append(
                {
                    "post_id": r["post_id"],
                    "title": r["title"],
                    "score": round(r["score"], 4),
                    "source_type": r["source_type"],
                    "snippet": r["text"][:120],
                }
            )

    if not sources:
        return _insufficient(answer, max_score)

    return {
        "answer": answer,
        "sources": sources,
        "mode": "answer",
        "max_score": max_score,
    }
