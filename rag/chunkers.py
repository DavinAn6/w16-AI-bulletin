"""실험용 청킹 전략.

- fixed_chunks: 글자 수 고정 + 글자 overlap
- semantic_chunks: 문장 임베딩 유사도로 주제 경계 분할
- hierarchical_chunks: 큰 parent 청크와 작은 child 청크 매핑
- 현재 운영 전략은 rag.chunker.chunk_text (문단·문장 경계 + 문장 overlap)
"""

import math

import llm
from rag.chunker import chunk_text, hard_split, split_sentences


def fixed_chunks(text, size=500, overlap=100):
    text = (text or "").strip()
    if not text:
        return []

    size = max(1, size)
    overlap = max(0, min(overlap, size - 1))
    step = size - overlap

    chunks = []
    for start in range(0, len(text), step):
        chunks.append(text[start : start + size])
        if start + size >= len(text):
            break
    return chunks


def _normalize(vec):
    norm = math.sqrt(sum(value * value for value in vec))
    return [value / norm for value in vec] if norm else vec


def _mean_vector(vectors):
    dim = len(vectors[0])
    mean = [sum(vec[i] for vec in vectors) / len(vectors) for i in range(dim)]
    return _normalize(mean)


def semantic_chunks(
    text,
    *,
    target=500,
    max_len=700,
    min_size=180,
    threshold=0.55,
    overlap=1,
    embed_fn=None,
):
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= target:
        return [text]

    embed_fn = embed_fn or llm.embed
    units = []
    for sentence in split_sentences(text):
        if len(sentence) > max_len:
            units.extend(hard_split(sentence, max_len))
        else:
            units.append(sentence)

    if len(units) <= 1:
        return ["\n".join(units)]

    vectors = [_normalize(vec) for vec in embed_fn(units)]

    chunks = []
    current = [units[0]]
    current_vectors = [vectors[0]]
    for sentence, vector in zip(units[1:], vectors[1:]):
        current_len = len("\n".join(current))
        candidate_len = len("\n".join(current + [sentence]))
        similarity = sum(
            a * b for a, b in zip(_mean_vector(current_vectors), vector)
        )
        boundary = candidate_len > max_len or (
            current_len >= min_size and similarity < threshold
        )

        if boundary:
            chunks.append("\n".join(current))
            carry = max(0, min(overlap, len(current)))
            if carry:
                current = current[-carry:] + [sentence]
                current_vectors = current_vectors[-carry:] + [vector]
            else:
                current = [sentence]
                current_vectors = [vector]
            while len(current) > 1 and len("\n".join(current)) > max_len:
                current.pop(0)
                current_vectors.pop(0)
        else:
            current.append(sentence)
            current_vectors.append(vector)

    if current:
        chunks.append("\n".join(current))
    return chunks


def hierarchical_chunks(
    text,
    *,
    child_target=300,
    child_max=500,
    child_overlap=1,
    parent_target=1500,
    parent_max=2000,
):
    text = (text or "").strip()
    if not text:
        return {"parents": [], "children": []}

    parents = chunk_text(
        text,
        target=parent_target,
        max_len=parent_max,
        overlap=0,
    )
    children = []
    for parent_index, parent in enumerate(parents):
        for piece in chunk_text(
            parent,
            target=child_target,
            max_len=child_max,
            overlap=child_overlap,
        ):
            children.append({"text": piece, "parent_index": parent_index})
    return {"parents": parents, "children": children}
