from pymongo.errors import PyMongoError

from app.errors import PostNotFoundError, ValidationError
from app.llm import AIError


def error_response(error):
    if isinstance(error, ValidationError):
        code, message = 'invalid_input', '도구 입력값을 확인해 주세요.'
    elif isinstance(error, PostNotFoundError):
        code, message = 'not_found', '게시글을 찾을 수 없습니다.'
    elif isinstance(error, AIError):
        code, message = 'ai_error', str(error)
    elif isinstance(error, PyMongoError):
        code, message = 'database_error', '데이터베이스 연결을 확인해 주세요.'
    else:
        code, message = 'internal_error', '도구 실행을 완료하지 못했습니다.'
    return {'ok': False, 'error': {'code': code, 'message': message}}
