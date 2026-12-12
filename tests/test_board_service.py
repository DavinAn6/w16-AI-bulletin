import mongomock
import pytest

from app import board_service
from app.llm import AIError
from app.errors import ValidationError


class FakeAI:
    model = 'test'
    embedding_model = 'test'
    dimensions = 3

    def __init__(self):
        self.summaries = 0

    def embed(self, texts):
        return [[0.1, 0.2, 0.3] for _ in texts]

    def summarize(self, document):
        self.summaries += 1
        return {'summary': document, 'truncated': False}


@pytest.fixture
def db():
    return mongomock.MongoClient(tz_aware=True).test


def data():
    return {'title': '수건 건조', 'body': '실내 건조 질문', 'author': '자취생', 'tags': ['세탁']}


def test_save_and_index_work_without_flask_context(db):
    ai = FakeAI()
    def provider():
        assert db.posts.count_documents({}) == 1  # AI 준비보다 원본 저장이 먼저다.
        return ai
    post = board_service.create_post(db, data(), provider)
    assert post['index_status'] == 'ready'
    comment = board_service.add_comment(db, post['id'], {'author': '이웃', 'body': '간격을 넓혀요'}, provider)
    assert comment['index_status'] == 'ready'
    assert db.post_chunks.find_one()['text'].endswith('이웃: 간격을 넓혀요')


def test_disabled_indexing_preserves_pending_response(db):
    post = board_service.create_post(db, data())
    assert post['index_status'] == 'pending'
    assert 'index_warning' not in post
    assert db.post_chunks.count_documents({}) == 0


def test_ai_configuration_failure_does_not_undo_post_or_comment(db):
    def unavailable():
        raise AIError('설정 실패', 503)
    post = board_service.create_post(db, data(), unavailable)
    assert post['index_status'] == 'failed' and post['index_warning']
    comment = board_service.add_comment(db, post['id'], {'author': 'a', 'body': '보존할 댓글'}, unavailable)
    assert comment['index_status'] == 'failed' and comment['index_warning']
    assert db.posts.find_one()['comments'][0]['body'] == '보존할 댓글'


def test_summary_cache_and_invalidation_without_flask_context(db):
    ai = FakeAI()
    post = board_service.create_post(db, data())
    assert board_service.summarize_thread(db, post['id'], lambda: ai)['cached'] is False
    assert board_service.summarize_thread(db, post['id'], lambda: ai)['cached'] is True
    assert ai.summaries == 1
    board_service.add_comment(db, post['id'], {'author': 'a', 'body': '새 댓글'})
    updated = board_service.summarize_thread(db, post['id'], lambda: ai)
    assert updated['cached'] is False and '새 댓글' in updated['summary']
    assert ai.summaries == 2


def test_invalid_summary_id_is_checked_before_ai_configuration(db):
    def unexpected():
        raise AssertionError('잘못된 ID에서는 AI를 준비하면 안 된다')
    with pytest.raises(ValidationError):
        board_service.summarize_thread(db, 'bad', unexpected)
