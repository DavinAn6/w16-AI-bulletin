"""태그 표기 통일. DB·시드·스크립트가 같은 규칙을 쓴다."""

import re

MAX_TAGS = 5


def normalize_tags(tags):
    """trim → '#' 제거 → 소문자 → 중복 제거 → 최대 5개."""
    if not tags:
        return []

    out, seen = [], set()
    for raw in tags:
        if not isinstance(raw, str):
            continue
        tag = raw.strip()
        if tag.startswith("#"):
            tag = tag[1:].strip()
        tag = re.sub(r"\s+", " ", tag).lower()
        if not tag or tag in seen:
            continue
        seen.add(tag)
        out.append(tag)
        if len(out) >= MAX_TAGS:
            break
    return out
