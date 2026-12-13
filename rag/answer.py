"""검색 결과를 근거로 답변을 만든다.

- 1콜: 모델이 답변과 used_refs를 함께 낸다.
- 2콜(RAG_GRADE): 분류 콜로 direct/case를 나누고, 답변에는 direct만 넣는다.
"""

import json
import re

import config
import llm
from rag import grade, packaging, retriever, summary
from rag.text import strip_fences

SYSTEM = """너는 학습 게시판 도우미다.
- 아래 [참고] 글에 있는 내용만 근거로 답한다.
- 참고에 없는 내용은 지어내지 말라.
- 답변은 JSON 객체 하나로만 출력한다: {"status": "answer" | "partial" | "none", "used_refs": [1, 2], "answer": "..."}
- status는 다음 기준으로 정한다.
  - "answer": 참고 글만 읽고 질문에 **완전히** 답할 수 있다.
  - "partial": 참고 글이 관련은 있지만 질문에 완전히 답하지는 못한다. 특히 질문이 목록·비교·일반 지식을 요구하는데 참고에 그 내용이 없으면 partial이다.
  - "none": 참고 글이 질문과 무관하다.
- partial일 때 answer는 "게시판에는 직접 답이 없습니다"로 시작하고, 참고에 있는 관련 내용만 요약한다.
- 답변은 질문자에게 설명하는 말투로 쓴다.
- 참고 글의 1인칭 경험·계획("저는", "검토 중이며", "~할 계획입니다")을 그대로 옮기지 말고, 필요하면 "그 글에서는 ~라고 합니다"처럼 작성자에게 귀속한다.
- 참고 글이 특정 장애 사례라면 일반 해결책처럼 일반화하지 말고 사례임을 밝힌다.
- used_refs에는 실제로 사용한 참고 번호만 넣는다. 없으면 [].
- answer는 한국어로 간결하게 쓴다."""

INSUFFICIENT = "게시판에서 이 질문에 답할 만한 근거를 찾지 못했습니다. 다른 키워드로 다시 질문해주세요."
NO_DIRECT = "게시판에는 직접 답이 없습니다. 관련 사례만 있습니다."
REFUSAL_MARK = "근거를 찾지 못했습니다"
VALID_STATUS = {"answer", "partial", "none"}


def _parse_output(raw):
    """(status, used_refs, answer)를 반환한다. JSON이 아니면 [참고 N] 정규식으로 폴백."""
    text = strip_fences(raw)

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

        status = (data.get("status") or "").strip().lower()
        if status not in VALID_STATUS:
            status = "answer" if used else "none"

        answer = (data.get("answer") or "").strip()
        if not answer:
            status = "none"
            answer = INSUFFICIENT
        return status, used, answer

    used = []
    for n in re.findall(r"\[참고\s*(\d+)\]", text):
        n = int(n)
        if n not in used:
            used.append(n)
    status = "answer" if used else "none"
    return status, used, text


def build_prompt(question, results):
    lines = []
    for i, r in enumerate(results, 1):
        label = "댓글" if r["source_type"] == "comment" else "본문"
        lines.append(f"[참고 {i}] {r['title']} ({label})")
        chunks = r.get("chunks") or [{"text": r["text"]}]
        for j, chunk in enumerate(chunks, 1):
            lines.append(f"({j}) {chunk['text']}")
    lines.append(f"[질문] {question}")
    return "\n\n".join(lines)


def _related(results):
    return [
        {
            "post_id": r["post_id"],
            "title": r["title"],
            "score": round(r["score"], 4),
            "source_type": r["source_type"],
            "snippet": r["text"][:120],
        }
        for r in results
    ]


def _insufficient(answer, max_score, related, cases=()):
    return {
        "answer": answer or INSUFFICIENT,
        "sources": [],
        "mode": "insufficient",
        "related": related,
        "cases": list(cases),
        "max_score": max_score,
    }


def answer_question(
    question,
    *,
    k=None,
    min_score=None,
    embed_fn=None,
    chat_fn=None,
    grade_fn=None,
    trace=None,
):
    min_score = config.MIN_SIMILARITY if min_score is None else min_score
    scoped = summary.answer_post_summary(question, chat_fn=chat_fn)
    if scoped is not None:
        return scoped

    mmr = config.RAG_PACKAGING == "mmr"
    retrieved = None
    if mmr:
        retrieved = retriever.search_chunks(
            question, k=config.RAG_CANDIDATES, embed_fn=embed_fn
        )
        results = retriever.group_posts(retrieved["chunks"], k=k)
    else:
        results = retriever.search(question, k=k, embed_fn=embed_fn)
    if trace is not None:
        trace["results"] = results
    max_score = round(max((r["score"] for r in results), default=0.0), 4)
    related = _related(results)

    if not results or max_score < min_score:
        return _insufficient(INSUFFICIENT, max_score, related)

    cases = []
    answer_results = results

    if grade.enabled():
        graded = grade.grade_refs(question, results, chat_fn=grade_fn)
        direct = [results[i - 1] for i in graded["direct"]]
        cases = [results[i - 1] for i in graded["case"]]

        if not direct:
            return {
                "answer": NO_DIRECT,
                "sources": [],
                "mode": "partial",
                "related": related,
                "cases": cases,
                "max_score": max_score,
            }

        answer_results = direct

    if mmr:
        allowed = {post["post_id"] for post in answer_results}
        candidates = [
            chunk
            for chunk in retrieved["chunks"]
            if chunk["post_id"] in allowed
        ]
        packaged = packaging.package_mmr(candidates)
    else:
        packaged = packaging.package_posts(answer_results)

    if not packaged:
        packaged = answer_results
    if trace is not None:
        trace["packaged"] = packaged

    prompt = build_prompt(question, packaged)
    if trace is not None:
        trace["prompt"] = prompt
    chat_fn = chat_fn or llm.chat
    raw = chat_fn(
        [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
        ],
        max_tokens=800,
    )

    status, used, answer = _parse_output(raw)

    if status == "none" or not used:
        return _insufficient(answer, max_score, related, cases)

    if status != "partial" and REFUSAL_MARK in answer:
        return _insufficient(answer, max_score, related, cases)

    sources = []
    for n in used:
        if 1 <= n <= len(packaged):
            r = packaged[n - 1]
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
        return _insufficient(answer, max_score, related, cases)

    return {
        "answer": answer,
        "sources": sources,
        "mode": status,
        "related": related,
        "cases": cases,
        "max_score": max_score,
    }
