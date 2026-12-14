"""MCP와 독립적인 읽기 도구: 조건 검색과 기존 태그 추천."""
import re
from collections import defaultdict
from datetime import datetime, timezone

from app import posts, rag
from app.errors import ValidationError


def clean_tags(tags):
    return posts.post_fields({'title': '검증', 'body': '검증', 'author': '검증', 'tags': tags})['tags']


def parse_date(value):
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except (ValueError, TypeError):
        raise ValidationError('날짜는 ISO 8601 형식이어야 합니다.') from None
    return parsed.replace(tzinfo=parsed.tzinfo or timezone.utc).astimezone(timezone.utc)


def validate_search(keyword=None, tags=None, date_from=None, date_to=None, limit=10):
    keyword = posts.text_field({'keyword': keyword}, 'keyword', 200) if keyword is not None else None
    tags = clean_tags(tags or [])
    start, end = parse_date(date_from), parse_date(date_to)
    if start and end and start > end:
        raise ValidationError('date_from은 date_to보다 늦을 수 없습니다.')
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValidationError('limit은 1~50의 정수여야 합니다.')
    return dict(keyword=keyword, tags=tags, date_from=start, date_to=end, limit=limit)


def search_posts(db, *, keyword=None, tags=None, date_from=None, date_to=None, limit=10):
    query = {}
    if keyword:
        query['$or'] = [{field: {'$regex': re.escape(keyword), '$options': 'i'}}
                        for field in ('title', 'body')]
    if tags:
        query['tags'] = {'$all': tags}
    dates = {op: value for op, value in (('$gte', date_from), ('$lte', date_to)) if value is not None}
    if dates:
        query['created_at'] = dates
    return {'posts': [posts.serialize(p) for p in db.posts.find(query).sort(
        [('created_at', -1), ('_id', -1)]).limit(limit)]}


def suggest_tags(db, title, body, ai_provider, existing_tags=None):
    # 검색 입력은 RAG의 1000자 제한에 맞춘다. 태그 생성을 위한 LLM 호출은 없다.
    question = (title + '\n' + body)[:1000]
    chunks = rag.search_chunks(db, question, ai_provider())
    scores = {}
    for chunk in chunks:
        if chunk['score'] >= rag.MIN_SCORE:
            identifier = chunk['post_id']
            scores[identifier] = max(scores.get(identifier, 0), chunk['score'])
    weights = defaultdict(float)
    excluded = set(existing_tags or [])
    for identifier, score in scores.items():
        post = posts.get_post(db, identifier)
        for tag in set(post['tags']) - excluded:
            weights[tag] += score
    return {'tags': sorted(weights, key=lambda tag: (-weights[tag], tag))[:5]}
