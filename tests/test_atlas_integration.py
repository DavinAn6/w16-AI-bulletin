"""실제 Atlas 검증은 --atlas 옵션을 명시한 경우에만 실행한다."""
from uuid import uuid4

import pytest

from app import create_app
from app.db import connect_database
from scripts.seed import seed_posts


def test_real_atlas_persistence(request):
    if not request.config.getoption('--atlas'):
        pytest.skip('실제 Atlas 검증: --atlas 필요')
    mongo, _ = connect_database()
    name = 'living_qa_test_' + uuid4().hex[:16]
    db = mongo[name]
    try:
        mongo.admin.command('ping')
        assert seed_posts(db) == 30
        assert seed_posts(db) == 0
        assert db.posts.count_documents({}) == 30
        client = create_app({'TESTING': True}, database=db).test_client()
        assert len(client.get('/api/posts').json['posts']) == 30
        response = client.post('/api/posts', json={
            'title': '접속 검증용 글', 'body': '테스트 DB에만 저장합니다.',
            'author': 'integration', 'tags': ['테스트'],
        })
        assert response.status_code == 201
        identifier = response.json['id']
        response = client.post(f'/api/posts/{identifier}/comments',
                               json={'author': '이웃', 'body': '저장 확인'})
        assert response.status_code == 201
        # 새 클라이언트에서도 저장한 데이터가 보이는지 확인한다.
        second_mongo, _ = connect_database()
        try:
            second = create_app({'TESTING': True}, database=second_mongo[name]).test_client()
            detail = second.get(f'/api/posts/{identifier}')
            assert detail.status_code == 200
            assert detail.json['comments'][0]['body'] == '저장 확인'
        finally:
            second_mongo.close()
    finally:
        # 이 실행에서 생성한 임시 DB만 정리한다. 실제 living_qa는 건드리지 않는다.
        assert name.startswith('living_qa_test_') and len(name) == len('living_qa_test_') + 16
        mongo.drop_database(name)
        mongo.close()
