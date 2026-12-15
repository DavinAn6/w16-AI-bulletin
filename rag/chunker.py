"""문단·문장 경계를 우선하는 청킹.

- target보다 짧은 글은 그대로 1청크 (패딩하지 않음)
- 긴 글은 문장 단위로 모아 target 근처에서 자른다
- overlap은 마지막 문장을 다음 청크 앞에 붙인다
"""

import re

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def split_sentences(text):
    out = []
    for paragraph in re.split(r"\n{2,}", text):
        for sentence in _SENTENCE_SPLIT.split(paragraph):
            sentence = sentence.strip()
            if sentence:
                out.append(sentence)
    return out


def hard_split(text, max_len):
    return [text[i : i + max_len] for i in range(0, len(text), max_len)]


def chunk_text(text, target=500, max_len=700, overlap=1):
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= target:
        return [text]

    units = []
    for sentence in split_sentences(text):
        if len(sentence) > max_len:
            units.extend(hard_split(sentence, max_len))
        else:
            units.append(sentence)

    chunks = []
    current = []
    for unit in units:
        candidate = "\n".join(current + [unit])
        if current and len(candidate) > target:
            chunks.append("\n".join(current))
            carry = current[-overlap:] if overlap > 0 else []
            current = carry + [unit]
            while current and len("\n".join(current)) > max_len:
                current.pop(0)
        else:
            current.append(unit)

    if current:
        chunks.append("\n".join(current))
    return chunks
