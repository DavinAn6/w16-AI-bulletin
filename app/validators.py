from app.errors import ValidationError


def clean_tags(tags):
    """입력 개수와 길이를 검사하고 처음 등장한 순서대로 중복을 제거한다."""
    if not isinstance(tags, list) or len(tags) > 10:
        raise ValidationError('tags: 태그를 최대 10개의 문자열 배열로 입력해 주세요.')
    cleaned = []
    for tag in tags:
        if not isinstance(tag, str) or not 1 <= len(tag.strip()) <= 30:
            raise ValidationError('tags: 각 태그는 1~30자의 문자열이어야 합니다.')
        tag = tag.strip()
        if tag not in cleaned:
            cleaned.append(tag)
    return cleaned
