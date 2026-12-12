from datetime import datetime, timezone

from bson import ObjectId
from app.errors import ValidationError, PostNotFoundError


def text_field(data, name, max_length):
    value = data.get(name)
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > max_length:
        raise ValidationError(f'{name}: 1~{max_length}자의 문자열을 입력해 주세요.')
    return value.strip()


def post_fields(data):
    title = text_field(data, 'title', 200)
    body = text_field(data, 'body', 20000)
    author = text_field(data, 'author', 80)
    tags = data.get('tags', [])
    if not isinstance(tags, list) or len(tags) > 10:
        raise ValidationError('tags: 태그를 최대 10개의 문자열 배열로 입력해 주세요.')
    cleaned = []
    for tag in tags:
        if not isinstance(tag, str) or not tag.strip() or len(tag.strip()) > 30:
            raise ValidationError('tags: 각 태그는 1~30자의 문자열이어야 합니다.')
        if tag.strip() not in cleaned:
            cleaned.append(tag.strip())
    return dict(title=title, body=body, author=author, tags=cleaned)


def object_id(post_id):
    if not ObjectId.is_valid(post_id):
        raise ValidationError('올바른 게시글 ID가 아닙니다.')
    return ObjectId(post_id)


def iso_time(value):
    return value.replace(tzinfo=value.tzinfo or timezone.utc).astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


def serialize(post):
    return {
        'id': str(post['_id']), 'title': post['title'], 'body': post['body'],
        'author': post['author'], 'tags': post['tags'],
        'comments': [dict(author=c['author'], body=c['body'], created_at=iso_time(c['created_at']))
                     for c in post['comments']],
        'created_at': iso_time(post['created_at']), 'updated_at': iso_time(post['updated_at']),
        'index_status': post['index_status'],
    }


def list_posts(db):
    # shortcut: 초기 목록은 최신 100개까지만 반환한다. 게시글이 늘면 페이지네이션을 추가한다.
    return [serialize(post) for post in db.posts.find().sort([('created_at', -1), ('_id', -1)]).limit(100)]


def get_post(db, post_id):
    post = db.posts.find_one({'_id': object_id(post_id)})
    if post is None:
        raise PostNotFoundError('게시글을 찾을 수 없습니다.')
    return serialize(post)


def create_post(db, data):
    post = post_fields(data)
    now = datetime.now(timezone.utc)
    post.update(comments=[], created_at=now, updated_at=now, index_status='pending', content_revision=1)
    post['_id'] = db.posts.insert_one(post).inserted_id
    return serialize(post)


def add_comment(db, post_id, data):
    identifier = object_id(post_id)
    comment = dict(author=text_field(data, 'author', 80), body=text_field(data, 'body', 5000),
                   created_at=datetime.now(timezone.utc))
    result = db.posts.update_one({'_id': identifier}, {
        '$push': {'comments': comment},
        '$set': {'updated_at': comment['created_at'], 'index_status': 'pending'},
        '$inc': {'content_revision': 1},
    })
    if not result.matched_count:
        raise PostNotFoundError('게시글을 찾을 수 없습니다.')
    return dict(author=comment['author'], body=comment['body'], created_at=iso_time(comment['created_at']))
