import asyncio

from flask import Blueprint, current_app, jsonify, request
from werkzeug.exceptions import BadRequest

from app import board_service, posts
from app.agent.runner import run
from app.llm import AIError, AIService
from app.rag import ask

api = Blueprint('api', __name__, url_prefix='/api')


def get_ai():
    if not current_app.config['AI_ENABLED']:
        raise AIError('테스트에서는 실제 AI 호출을 사용하지 않습니다.', 503)
    if current_app.extensions['ai'] is None:
        current_app.extensions['ai'] = AIService()
    return current_app.extensions['ai']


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
    post = board_service.create_post(
        current_app.extensions['database'], payload(), get_ai if current_app.config['AI_ENABLED'] else None,
    )
    return jsonify(post), 201, {'Location': f"/api/posts/{post['id']}"}


@api.post('/posts/<post_id>/comments')
def add_comment(post_id):
    comment = board_service.add_comment(
        current_app.extensions['database'], post_id, payload(),
        get_ai if current_app.config['AI_ENABLED'] else None,
    )
    return jsonify(comment), 201


@api.post('/posts/<post_id>/summary')
def summarize(post_id):
    return jsonify(board_service.summarize_thread(current_app.extensions['database'], post_id, get_ai))


@api.post('/agent/run')
def agent_run():
    data = payload()
    return jsonify(asyncio.run(run(current_app.extensions['database'], get_ai(), data)))


@api.post('/rag/ask')
def rag_ask():
    question = posts.text_field(payload(), 'question', 1000)
    return jsonify(ask(current_app.extensions['database'], question, get_ai()))
