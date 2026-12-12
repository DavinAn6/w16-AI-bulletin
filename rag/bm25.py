"""한국어에 맞춘 최소 BM25. 87청크 규모에서는 전수 계산으로 충분하다."""

import math
import re
from collections import Counter

TOKEN_RE = re.compile(r"[가-힣A-Za-z0-9]+")

STOPWORDS = {
    "어떻게", "뭐야", "뭐임", "알려줘", "알려줘요", "그리고", "이거", "좀",
    "무엇", "어떤", "왜", "어디", "언제", "누가", "인가요", "인가", "해요",
    "있나요", "있어", "있음", "하는", "하면", "해서", "합니다", "입니다",
}

PARTICLES = (
    "으로서", "으로써", "에서", "으로", "에게", "한테", "까지", "부터",
    "보다", "처럼", "만큼", "이라", "라고", "라는", "이나", "든지",
    "를", "을", "이", "가", "은", "는", "에", "의", "로", "와", "과",
    "도", "만", "랑",
)
PARTICLES = tuple(sorted(PARTICLES, key=len, reverse=True))

K1 = 1.2
B = 0.75


def strip_particle(token):
    for particle in PARTICLES:
        if token.endswith(particle) and len(token) - len(particle) >= 2:
            return token[: -len(particle)]
    return token


def tokenize(text):
    tokens = []
    for raw in TOKEN_RE.findall((text or "").lower()):
        token = strip_particle(raw)
        if len(token) < 2 or token in STOPWORDS:
            continue
        tokens.append(token)
    return tokens


def scores(query, docs, docs_tokens=None):
    """docs: [{"id": ..., "text": ...}] → {id: bm25 score}"""
    if not docs:
        return {}

    if docs_tokens is None:
        docs_tokens = [tokenize(d["text"]) for d in docs]

    query_tokens = tokenize(query)
    if not query_tokens:
        return {d["id"]: 0.0 for d in docs}

    n = len(docs)
    df = Counter()
    for tokens in docs_tokens:
        for token in set(tokens):
            df[token] += 1

    avgdl = sum(len(t) for t in docs_tokens) / n

    result = {}
    for doc, tokens in zip(docs, docs_tokens):
        tf = Counter(tokens)
        dl = len(tokens)
        score = 0.0
        for term in query_tokens:
            freq = tf[term]
            if not freq:
                continue
            idf = math.log(1 + (n - df[term] + 0.5) / (df[term] + 0.5))
            denom = freq + K1 * (1 - B + B * dl / avgdl) if avgdl else freq
            score += idf * (freq * (K1 + 1)) / denom
        result[doc["id"]] = score
    return result
