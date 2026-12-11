import mongomock
import pytest

from app import create_app
from app.indexing import active_chunks, index_post, split_document, to_document
from app.llm import AIError
from app.posts import add_comment, create_post


class FakeAI:
    embedding_model = 'test-embedding'
    dimensions = 3

    def __init__(self):
        self.calls = 0
        self.fail = False
        self.on_embed = None

    def embed(self, texts):
        self.calls += 1
        if self.on_embed:
            self.on_embed()
        if self.fail:
            raise AIError('AI 연결에 실패했습니다.', 503)
        return [[0.1, 0.2, 0.3] for _ in texts]

    def summarize(self, document):
        if self.fail:
            raise AIError('AI 연결에 실패했습니다.', 503)
        assert '[댓글]' in document
        return {'summary': '질문과 댓글의 의견을 요약합니다.', 'truncated': False}


@pytest.fixture
def setup():
    db = mongomock.MongoClient(tz_aware=True).living_qa
    ai = FakeAI()
    post = create_post(db, {'title': '수건 건조', 'body': '실내 건조 방법', 'author': 'a', 'tags': ['세탁']})
    return db, ai, post


def test_document_includes_all_fields_and_unicode_chunks(setup):
    db, ai, post = setup
    add_comment(db, post['id'], {'author': '이웃', 'body': '간격을 넓혀요'})
    from bson import ObjectId
    document = to_document(db.posts.find_one({'_id': ObjectId(post['id'])}))
    for value in ['수건 건조', '실내 건조 방법', '세탁', '간격을 넓혀요', '[댓글]']:
        assert value in document
    text = '한글과 이모지 🏠 ' * 1000
    chunks = split_document(text)
    assert len(chunks) > 1
    import tiktoken
    encoding = tiktoken.get_encoding('cl100k_base')
    assert all(0 < len(encoding.encode(c)) <= 500 for c in chunks)
    assert all('�' not in c for c in chunks)
    assert chunks[0] == text[:len(chunks[0])]


def test_index_skip_update_and_failure_preserves_active_chunks(setup):
    db, ai, post = setup
    assert index_post(db, post['id'], ai)['status'] == 'ready'
    original = list(active_chunks(db, post['id']))
    assert original and len(original[0]['embedding']) == 3
    assert index_post(db, post['id'], ai)['status'] == 'skipped'
    assert ai.calls == 1
    add_comment(db, post['id'], {'author': 'b', 'body': '새로운 의견'})
    ai.fail = True
    assert index_post(db, post['id'], ai)['status'] == 'failed'
    assert list(active_chunks(db, post['id'])) == original
    ai.fail = False
    assert index_post(db, post['id'], ai)['status'] == 'ready'
    assert db.post_chunks.count_documents({}) == len(list(active_chunks(db, post['id'])))
    assert '새로운 의견' in list(active_chunks(db, post['id']))[0]['text']


def test_concurrent_comment_does_not_publish_stale_index(setup):
    db, ai, post = setup
    ai.on_embed = lambda: add_comment(db, post['id'], {'author': 'b', 'body': '동시에 작성된 댓글'})
    assert index_post(db, post['id'], ai)['status'] == 'pending'
    assert list(active_chunks(db, post['id'])) == []
    assert db.post_chunks.count_documents({}) == 0


@pytest.mark.parametrize('vectors', [[[float('nan')]], [None], [], [[0.1, 0.2, 'bad']]])
def test_bad_embedding_is_not_published(setup, vectors):
    db, ai, post = setup
    ai.embed = lambda texts: vectors
    assert index_post(db, post['id'], ai)['status'] == 'failed'
    assert db.post_chunks.count_documents({}) == 0


def test_partial_chunk_write_failure_preserves_previous_index(setup, monkeypatch):
    from pymongo.errors import ConnectionFailure
    db, ai, post = setup
    index_post(db, post['id'], ai)
    original = list(active_chunks(db, post['id']))
    add_comment(db, post['id'], {'author': 'b', 'body': '변경된 댓글'})
    insert = db.post_chunks.insert_many
    def partial_failure(documents):
        insert(documents[:1])
        raise ConnectionFailure('test write failure')
    monkeypatch.setattr(db.post_chunks, 'insert_many', partial_failure)
    assert index_post(db, post['id'], ai)['status'] == 'failed'
    assert list(active_chunks(db, post['id'])) == original
    assert db.post_chunks.count_documents({}) == len(original)


def test_lost_publish_acknowledgement_keeps_active_chunks(setup, monkeypatch):
    from pymongo.errors import ConnectionFailure
    db, ai, post = setup
    update = db.posts.update_one
    def lost_ack(filter, changes, **kwargs):
        result = update(filter, changes, **kwargs)
        if 'index_version' in changes.get('$set', {}):
            raise ConnectionFailure('write committed but acknowledgement lost')
        return result
    monkeypatch.setattr(db.posts, 'update_one', lost_ack)
    assert index_post(db, post['id'], ai)['status'] == 'ready'
    assert len(list(active_chunks(db, post['id']))) > 0
    assert index_post(db, post['id'], ai)['status'] == 'skipped'


def test_summary_and_save_failure_are_separate(setup):
    db, ai, post = setup
    client = create_app({'TESTING': True}, database=db, ai=ai).test_client()
    result = client.post(f"/api/posts/{post['id']}/summary")
    assert result.status_code == 200
    assert result.json['summary']
    assert client.post('/api/posts/bad/summary').status_code == 400
    ai.fail = True
    assert client.post(f"/api/posts/{post['id']}/summary").json['cached'] is True
    add_comment(db, post['id'], {'author': 'b', 'body': '캐시 무효화'})
    assert client.post(f"/api/posts/{post['id']}/summary").status_code == 503
    created = client.post('/api/posts', json={'title': '새 글', 'body': '보존', 'author': 'a'})
    assert created.status_code == 201
    assert created.json['index_status'] == 'failed'
    assert created.json['index_warning']
    comment = client.post(f"/api/posts/{post['id']}/comments", json={'author': 'a', 'body': '댓글 보존'})
    assert comment.status_code == 201
    assert comment.json['index_status'] == 'failed'
    assert client.get(f"/api/posts/{post['id']}").json['comments'][-1]['body'] == '댓글 보존'
