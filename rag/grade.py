"""검색 결과를 direct(직접 답) / case(관련 사례)로 분류한다.

8B 모델이 한 번의 생성에서 답변과 근거 선택을 동시에 하면 사례를 답에 섞는다.
그래서 분류를 별도 호출로 분리하고, 답변에는 direct만 넣는다.
"""

import json
import re

import config
import llm

SYSTEM = """너는 검색 결과를 분류한다.
- direct: 질문에 **일반적으로 적용할 수 있는** 해결 방법이나 설명.
- case: 특정 장애·프로젝트에서 겪은 일이나 세운 계획.
  - "검토 중", "개선할 계획", "~할 예정" 같은 계획 표현이 있으면 case다.
  - case는 다른 사람의 질문에 대한 답으로 쓰지 않는다.
- 무관한 것은 둘 다에 넣지 않는다.
JSON만 출력한다: {"direct": [1], "case": [2]}"""


def _strip_fences(text):
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[A-Za-z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def enabled():
    mode = (config.RAG_GRADE or "auto").lower()
    if mode == "on":
        return True
    if mode == "off":
        return False
    base = config.LLM_BASE_URL or ""
    return "localhost" in base or "127.0.0.1" in base


def _format(question, results):
    lines = [f"[질문] {question}"]
    for i, r in enumerate(results, 1):
        snippet = r["text"][:100].replace("\n", " ")
        lines.append(f"[참고 {i}] {r['title']} — {snippet}")
    return "\n".join(lines)


def _valid(values, n):
    out = []
    for value in values or []:
        if isinstance(value, str):
            match = re.search(r"\d+", value)
            if match:
                value = match.group()
        try:
            index = int(value)
        except (TypeError, ValueError):
            continue
        if 1 <= index <= n and index not in out:
            out.append(index)
    return out


def _parse(raw, n):
    text = _strip_fences(raw)
    try:
        data = json.loads(text, strict=False)
    except (json.JSONDecodeError, TypeError):
        data = None

    if not isinstance(data, dict):
        # 분류 실패 시 1콜처럼 동작한다 (답을 막지 않는다)
        return list(range(1, n + 1)), []

    direct = _valid(data.get("direct"), n)
    case = [i for i in _valid(data.get("case"), n) if i not in direct]

    if not direct and not case:
        return list(range(1, n + 1)), []
    return direct, case


PLAN_MARKERS = ("검토 중", "개선할 계획", "할 예정", "개선할 예정", "도입할 계획")


def _demote_plans(direct, case, results):
    for index in list(direct):
        text = results[index - 1]["text"]
        if any(marker in text for marker in PLAN_MARKERS):
            direct.remove(index)
            if index not in case:
                case.append(index)
    direct.sort()
    case.sort()
    return direct, case


def grade_refs(question, results, chat_fn=None):
    if not results:
        return {"direct": [], "case": []}

    chat_fn = chat_fn or llm.chat
    raw = chat_fn(
        [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": _format(question, results)},
        ],
        max_tokens=200,
    )
    direct, case = _parse(raw, len(results))
    direct, case = _demote_plans(direct, case, results)
    return {"direct": direct, "case": case}
