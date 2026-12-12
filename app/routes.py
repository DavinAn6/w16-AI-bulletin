import hashlib

from flask import Blueprint, current_app, jsonify, request
from werkzeug.exceptions import BadRequest
from pymongo.errors import PyMongoError

from app import posts
from app.indexing import index_post, to_document
from app.llm import AIError, AIService
from app.rag import ask

api = Blueprint('api', __name__, url_prefix='/api')


def get_ai():
    if not current_app.config['AI_ENABLED']:
        raise AIError('테스트에서는 실제 AI 호출을 사용하지 않습니다.', 503)
    if current_app.extensions['ai'] is None:
        current_app.extensions['ai'] = AIService()
    return current_app.extensions['ai']


def update_index(post_id):
    if not current_app.config['AI_ENABLED']:
        return {'status': 'pending'}
    db = current_app.extensions['database']
    try:
        return index_post(db, post_id, get_ai())
    except AIError:
        try:
            db.posts.update_one({'_id': posts.object_id(post_id), 'index_status': 'pending'}, {'$set': {'index_status': 'failed', 'index_error': 'AIConfigurationError'}})
        except PyMongoError:
            current_app.logger.warning('Could not record AI configuration failure')
        return {'status': 'failed', 'warning': '저장은 완료했지만 AI 검색 설정을 확인해야 합니다.'}
    except PyMongoError:
        return {'status': 'failed', 'warning': '저장은 완료했지만 검색 데이터베이스 연결을 확인해야 합니다.'}


def payload():
    if not request.is_json:
        raise BadRequest('JSON 요청을 보내 주세요.')
    data = request.get_json()
    if not isinstance(data, dict):
        raise BadRequest('JSON 객체를 보내 주세요.')
    return data


@api.get('/posts')
def list_posts():
    return jsonify(posts=posts.list_posts(current_app.extensions['database']))


@api.get('/posts/<post_id>')
def get_post(post_id):
    return jsonify(posts.get_post(current_app.extensions['database'], post_id))


@api.post('/posts')
def create_post():
    post = posts.create_post(current_app.extensions['database'], payload())
    indexing = update_index(post['id'])
    post['index_status'] = indexing['status']
    if indexing.get('warning'):
        post['index_warning'] = indexing['warning']
    return jsonify(post), 201, {'Location': f"/api/posts/{post['id']}"}


@api.post('/posts/<post_id>/comments')
def add_comment(post_id):
    comment = posts.add_comment(current_app.extensions['database'], post_id, payload())
    indexing = update_index(post_id)
    comment['index_status'] = indexing['status']
    if indexing.get('warning'):
        comment['index_warning'] = indexing['warning']
    return jsonify(comment), 201


@api.post('/posts/<post_id>/summary')
def summarize(post_id):
    db = current_app.extensions['database']
    post = posts.get_post(db, post_id)
    ai = get_ai()
    document = to_document(post)
    version = hashlib.sha256((getattr(ai, 'model', 'test') + document).encode()).hexdigest()
    stored = db.posts.find_one({'_id': posts.object_id(post_id)})
    cached = stored.get('summary_cache', {})
    if cached.get('version') == version:
        return jsonify(**cached['result'], cached=True)
    result = ai.summarize(document)
    db.posts.update_one({'_id': stored['_id']}, {'$set': {'summary_cache': {'version': version, 'result': result}}})
    return jsonify(**result, cached=False)


@api.post('/rag/ask')
def rag_ask():
    question = posts.text_field(payload(), 'question', 1000)
    return jsonify(ask(current_app.extensions['database'], question, get_ai()))
