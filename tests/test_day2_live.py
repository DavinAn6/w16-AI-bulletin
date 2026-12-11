from uuid import uuid4

import pytest

from app import create_app
from app.db import connect_database, load_settings
from app.indexing import active_chunks
from app.llm import AIService


def test_live_summary_and_automatic_reindex(request):
    if not request.config.getoption('--live-ai'):
        pytest.skip('유료 API 검증은 --live-ai 필요')
    mongo, _ = connect_database()
    name = 'living_qa_test_' + uuid4().hex[:16]
    db = mongo[name]
    try:
        client = create_app({'TESTING': True}, database=db, ai=AIService()).test_client()
        response = client.post('/api/posts', json={
            'title': '수건 실내 건조', 'body': '건조대의 간격을 넓히는 방법이 궁금해요.',
            'author': '통합테스트', 'tags': ['수건', '세탁'],
        })
        assert response.status_code == 201
        post = response.json
        assert post['index_status'] == 'ready'
        first = list(active_chunks(db, post['id']))
        assert len(first[0]['embedding']) == 1536
        response = client.post(f"/api/posts/{post['id']}/comments", json={
            'author': '이웃', 'body': '수건이 겹치지 않도록 널고 공기가 통하게 해요.',
        })
        assert response.status_code == 201
        assert response.json['index_status'] == 'ready'
        changed = list(active_chunks(db, post['id']))
        assert changed[0]['source_version'] != first[0]['source_version']
        assert '겹치지 않도록' in changed[0]['text']
        assert db.post_chunks.count_documents({}) == len(changed)
        summary = client.post(f"/api/posts/{post['id']}/summary")
        assert summary.status_code == 200
        assert summary.json['summary']
        assert summary.json['cached'] is False
        assert client.post(f"/api/posts/{post['id']}/summary").json['cached'] is True
    finally:
        assert name.startswith('living_qa_test_') and len(name) == 31
        mongo.drop_database(name)
        mongo.close()


def test_live_vector_index_can_query_active_seed(request):
    if not request.config.getoption('--live-ai'):
        pytest.skip('실제 Atlas 색인 검증은 --live-ai 필요')
    mongo, db = connect_database()
    try:
        post = db.posts.find_one({'seed_key': 'living-qa-v1-01'})
        assert post is not None and post['index_status'] == 'ready'
        chunk = list(active_chunks(db, str(post['_id'])))[0]
        results = list(db.post_chunks.aggregate([
            {'$vectorSearch': {'index': load_settings().get('VECTOR_INDEX_NAME') or 'post_chunks_vector',
                               'path': 'embedding', 'queryVector': chunk['embedding'], 'numCandidates': 100, 'limit': 5}},
            {'$lookup': {'from': 'posts', 'localField': 'post_id', 'foreignField': '_id', 'as': 'post'}},
            {'$match': {'$expr': {'$eq': ['$source_version', {'$arrayElemAt': ['$post.index_version', 0]}]}}},
            {'$project': {'post_id': 1}},
        ]))
        assert any(result['post_id'] == post['_id'] for result in results)
    finally:
        mongo.close()
