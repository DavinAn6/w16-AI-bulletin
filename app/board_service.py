"""HTTP와 MCP가 공유할 게시판 작업 흐름. Flask 요청 문맥에 의존하지 않는다."""
import hashlib
import logging

from pymongo.errors import PyMongoError

from app import posts
from app.indexing import index_post, to_document
from app.llm import AIError
from app.summary import summarize_document

logger = logging.getLogger(__name__)


def update_index(db, post_id, ai_provider=None):
    """AI는 저장 후 준비한다. provider가 없으면 색인을 실행하지 않는다."""
    if ai_provider is None:
        return {'status': 'pending'}
    try:
        return index_post(db, post_id, ai_provider())
    except AIError:
        try:
            db.posts.update_one({'_id': posts.object_id(post_id), 'index_status': 'pending'},
                                {'$set': {'index_status': 'failed', 'index_error': 'AIConfigurationError'}})
        except PyMongoError:
            logger.warning('Could not record AI configuration failure')
        return {'status': 'failed', 'warning': '저장은 완료했지만 AI 검색 설정을 확인해야 합니다.'}
    except PyMongoError:
        return {'status': 'failed', 'warning': '저장은 완료했지만 검색 데이터베이스 연결을 확인해야 합니다.'}


def create_post(db, data, ai_provider=None):
    post = posts.create_post(db, data)
    indexing = update_index(db, post['id'], ai_provider)
    post['index_status'] = indexing['status']
    if indexing.get('warning'):
        post['index_warning'] = indexing['warning']
    return post


def add_comment(db, post_id, data, ai_provider=None):
    comment = posts.add_comment(db, post_id, data)
    indexing = update_index(db, post_id, ai_provider)
    comment['index_status'] = indexing['status']
    if indexing.get('warning'):
        comment['index_warning'] = indexing['warning']
    return comment


def summarize_thread(db, post_id, ai_provider):
    """글 조회·요약 캐시·AI 실행을 담당한다. provider는 인자 없는 AI 공급 함수다."""
    post = posts.get_post_record(db, post_id)
    ai = ai_provider()
    document = to_document(post)
    version = hashlib.sha256((getattr(ai, 'model', 'test') + document).encode()).hexdigest()
    cached = post.get('summary_cache', {})
    if cached.get('version') == version:
        return dict(cached['result'], cached=True)
    result = summarize_document(ai, document)
    # 이전 seed에는 revision이 없다. 첫 댓글이 달리면 이 조건도 더 이상 일치하지 않는다.
    db.posts.update_one(
        {'_id': post['_id'], 'content_revision': post.get('content_revision', {'$exists': False})},
        {'$set': {'summary_cache': {'version': version, 'result': result}}},
    )
    return dict(result, cached=False)
