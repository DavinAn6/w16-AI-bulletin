"""MCP 도구 설명과 입출력 JSON 스키마."""
from app.retrieval import TOP_K

STRING = {'type': 'string', 'minLength': 1}
ID = dict(STRING, pattern='^[a-fA-F0-9]{24}$')
TAGS = {'type': 'array', 'maxItems': 10, 'items': dict(STRING, maxLength=30)}


def schema(properties, required=()):
    return {'type': 'object', 'properties': properties, 'required': list(required), 'additionalProperties': False}


INPUTS = {
    'search_posts': schema({'keyword': dict(STRING, maxLength=200), 'tags': TAGS,
                            'date_from': STRING, 'date_to': STRING,
                            'limit': {'type': 'integer', 'minimum': 1, 'maximum': 50, 'default': 10}}),
    'get_post': schema({'post_id': ID}, ['post_id']),
    'suggest_tags': schema({'title': dict(STRING, maxLength=200), 'body': dict(STRING, maxLength=20000),
                            'existing_tags': TAGS,
                            'candidates': {
                                'type': 'array', 'maxItems': TOP_K,
                                'description': '같은 초안의 검색 후보. 생략하면 검색하고 빈 배열이면 추천하지 않는다.',
                                'items': schema({'post_id': ID,
                                                 'score': {'type': 'number', 'minimum': 0, 'maximum': 1}},
                                                ['post_id', 'score']),
                            }}, ['title', 'body']),
    'summarize_thread': schema({'post_id': ID}, ['post_id']),
}
DESCRIPTIONS = {
    'search_posts': '제목·본문 키워드, 모든 지정 태그, 생성일 범위(양 끝 포함)로 최신 글을 검색한다.',
    'get_post': '게시글 ID로 본문과 댓글을 조회한다.',
    'suggest_tags': '제목·본문과 유사한 글의 기존 태그를 최대 5개 추천한다. embedding 비용이 발생할 수 있다.',
    'summarize_thread': '게시글과 댓글을 요약한다. 캐시가 없으면 AI 비용이 발생한다.',
}
POST = schema({
    'id': ID, 'title': STRING, 'body': STRING, 'author': STRING, 'tags': TAGS,
    'comments': {'type': 'array', 'items': schema({'author': STRING, 'body': STRING, 'created_at': STRING},
                                               ['author', 'body', 'created_at'])},
    'created_at': STRING, 'updated_at': STRING, 'index_status': STRING,
}, ['id', 'title', 'body', 'author', 'tags', 'comments', 'created_at', 'updated_at', 'index_status'])
DATA = {
    'search_posts': schema({'posts': {'type': 'array', 'items': POST}}, ['posts']),
    'get_post': POST,
    'suggest_tags': schema({'tags': dict(TAGS, maxItems=5)}, ['tags']),
    'summarize_thread': schema({'summary': STRING, 'truncated': {'type': 'boolean'},
                                'cached': {'type': 'boolean'}}, ['summary', 'truncated', 'cached']),
}


def output_schema(name):
    return {'anyOf': [schema({'ok': {'const': True}, 'data': DATA[name]}, ['ok', 'data']),
                      schema({'ok': {'const': False}, 'error': schema({'code': STRING, 'message': STRING},
                                                                     ['code', 'message'])}, ['ok', 'error'])],
            'type': 'object'}
