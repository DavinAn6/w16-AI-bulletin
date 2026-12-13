"""답변 eval 보조: 출처·거절·문구 검사."""


def _titles(items):
    return [item.get("title", "") for item in items or []]


def check_source(case, result):
    if case.get("label") == "unrelated":
        return not result.get("sources")

    expected = case.get("expected_post")
    if not expected:
        return None

    titles = _titles(result.get("sources"))
    if case.get("label") == "related":
        titles += _titles(result.get("related"))
    return any(expected in title for title in titles)


def check_refusal(case, result):
    label = case.get("label")
    if label == "unrelated":
        return result.get("mode") == "insufficient" and not result.get("sources")
    if label == "related":
        return result.get("mode") in {"partial", "insufficient"}
    return result.get("mode") != "insufficient"


def count_phrases(text, phrases):
    text = text or ""
    missing = [phrase for phrase in phrases or [] if phrase not in text]
    return len(phrases or []) - len(missing), len(phrases or []), missing


def evaluate_case(case, result, contexts=None):
    answer = result.get("answer", "")
    include_hits, include_total, missing = count_phrases(
        answer, case.get("must_include")
    )
    must_not_hits = [
        phrase for phrase in case.get("must_not") or [] if phrase in answer
    ]

    context_hits = context_total = None
    if contexts is not None:
        context_hits, context_total, _ = count_phrases(
            "\n".join(contexts), case.get("must_include")
        )

    return {
        "source_ok": check_source(case, result),
        "refusal_ok": check_refusal(case, result),
        "include_hits": include_hits,
        "include_total": include_total,
        "missing": missing,
        "must_not_hits": must_not_hits,
        "context_hits": context_hits,
        "context_total": context_total,
        "needs_review": bool(missing or must_not_hits),
    }
