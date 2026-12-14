"""MCP 경계: 스키마, 검증, 안전한 오류 응답과 호출 기록."""
import json
import logging
import time
from datetime import datetime

from jsonschema import Draft202012Validator
from pymongo.errors import PyMongoError

from app import board_service, board_tools, posts
from app.errors import ValidationError, PostNotFoundError
from app.llm import AIError

logger = logging.getLogger('board.mcp')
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
                            'existing_tags': TAGS}, ['title', 'body']),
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


def validate(name, arguments):
    if name not in INPUTS:
        raise ValidationError('등록되지 않은 도구입니다.')
    if not Draft202012Validator(INPUTS[name]).is_valid(arguments):
        raise ValidationError('도구 입력 스키마를 확인해 주세요.')
    args = dict(arguments)
    if name == 'search_posts':
        return board_tools.validate_search(**args)
    if name in ('get_post', 'summarize_thread'):
        posts.object_id(args['post_id'])
    if name == 'suggest_tags':
        args['title'] = posts.text_field(args, 'title', 200)
        args['body'] = posts.text_field(args, 'body', 20000)
        args['existing_tags'] = board_tools.clean_tags(args.get('existing_tags', []))
    return args


class ToolService:
    def __init__(self, database_provider, ai_provider):
        self.database_provider = database_provider
        self.ai_provider = ai_provider

    def call(self, name, arguments):
        started = time.perf_counter()
        validated = None
        try:
            validated = validate(name, arguments)
            db = self.database_provider()
            if name == 'search_posts':
                data = board_tools.search_posts(db, **validated)
            elif name == 'get_post':
                data = posts.get_post(db, **validated)
            elif name == 'suggest_tags':
                data = board_tools.suggest_tags(db, ai_provider=self.ai_provider, **validated)
            else:
                data = board_service.summarize_thread(db, validated['post_id'], self.ai_provider)
            Draft202012Validator(DATA[name]).validate(data)
            result = {'ok': True, 'data': data}
        except ValidationError:
            result = self.error('invalid_input', '도구 입력값을 확인해 주세요.')
        except PostNotFoundError:
            result = self.error('not_found', '게시글을 찾을 수 없습니다.')
        except AIError as error:
            result = self.error('ai_error', error.args[0])
        except PyMongoError:
            result = self.error('database_error', '데이터베이스 연결을 확인해 주세요.')
        except Exception:
            result = self.error('internal_error', '도구 실행을 완료하지 못했습니다.')
        logger.info(json.dumps({'tool': name if name in INPUTS else 'unknown',
                               'arguments': validated, 'ok': result['ok'],
                               'error_code': result.get('error', {}).get('code'),
                               'duration_ms': round((time.perf_counter() - started) * 1000, 2)},
                              ensure_ascii=True, default=lambda value: value.isoformat() if isinstance(value, datetime) else str(value)))
        return result

    @staticmethod
    def error(code, message):
        return {'ok': False, 'error': {'code': code, 'message': message}}
