from unittest.mock import Mock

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

    def generate_text(self, instructions, text, *, max_output_tokens):
        self.summaries += 1
        return text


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


def test_summary_reads_once_per_request(db, monkeypatch):
    ai = FakeAI()
    post = board_service.create_post(db, data())
    read = Mock(wraps=db.posts.find_one)
    monkeypatch.setattr(db.posts, 'find_one', read)
    for cached in (False, True):
        result = board_service.summarize_thread(db, post['id'], lambda: ai)
        assert result['cached'] is cached
        assert read.call_count == 1
        read.reset_mock()


@pytest.mark.parametrize('legacy', [False, True])
def test_slow_summary_cannot_replace_newer_comment_summary(db, legacy):
    post_id = board_service.create_post(db, data())['id']
    if legacy:
        db.posts.update_one({}, {'$unset': {'content_revision': ''}})
    ai = FakeAI()

    class SlowAI(FakeAI):
        def generate_text(self, instructions, text, *, max_output_tokens):
            # 첫 요청이 생성 중인 동안 새 댓글과 두 번째 요약이 먼저 저장된다.
            board_service.add_comment(db, post_id, {'author': '이웃', 'body': '새 댓글'})
            board_service.summarize_thread(db, post_id, lambda: ai)
            return text

    first = board_service.summarize_thread(db, post_id, SlowAI)
    assert '새 댓글' not in first['summary']
    latest = board_service.summarize_thread(db, post_id, lambda: ai)
    assert latest['cached'] and '새 댓글' in latest['summary']
    assert ai.summaries == 1


def test_invalid_summary_id_is_checked_before_ai_configuration(db):
    def unexpected():
        raise AssertionError('잘못된 ID에서는 AI를 준비하면 안 된다')
    with pytest.raises(ValidationError):
        board_service.summarize_thread(db, 'bad', unexpected)
