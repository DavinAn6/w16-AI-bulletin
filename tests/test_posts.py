import mongomock
import pytest
from bson import ObjectId
from pymongo.errors import ConnectionFailure

from app import create_app
from scripts.seed import seed_posts


@pytest.fixture
def db():
    return mongomock.MongoClient(tz_aware=True).living_qa


@pytest.fixture
def client(db):
    return create_app({'TESTING': True}, database=db).test_client()


def post_data():
    return {'title': ' 프라이팬 요리 ', 'body': '전자레인지 없이 저녁 만들기',
            'author': '혼밥러', 'tags': ['요리', '자취', '요리']}


def test_web_entry_and_assets(client):
    response = client.get('/')
    assert response.status_code == 200
    assert response.content_type.startswith('text/html')
    assert '자취 생활 Q&A' in response.get_data(as_text=True)
    assert 'type="module" src="/static/js/app.js"' in response.get_data(as_text=True)
    for module in ('app', 'common', 'posts', 'assistant', 'review'):
        asset = client.get(f'/static/js/{module}.js')
        assert asset.status_code == 200 and 'javascript' in asset.mimetype
    assert client.get('/static/style.css').status_code == 200


def test_create_list_detail_and_comment(client, db):
    assert client.get('/api/posts').json == {'posts': []}
    created = client.post('/api/posts', json=post_data())
    assert created.status_code == 201
    post = created.json
    assert post['title'] == '프라이팬 요리'
    assert post['tags'] == ['요리', '자취']
    assert post['created_at'].endswith('Z')
    assert '_id' not in post
    assert post['index_status'] == 'pending'
    assert client.get('/api/posts').json['posts'][0]['id'] == post['id']
    comment = client.post(f"/api/posts/{post['id']}/comments",
                          json={'author': '이웃', 'body': '계란볶음밥 추천해요'})
    assert comment.status_code == 201
    detail = client.get(f"/api/posts/{post['id']}").json
    assert detail['comments'][0]['body'] == '계란볶음밥 추천해요'
    assert detail['comments'][0]['created_at'].endswith('Z')
    assert db.posts.count_documents({}) == 1


@pytest.mark.parametrize('patch', [
    {'title': ''}, {'title': '   '}, {'body': ''}, {'author': []},
    {'title': {'$ne': ''}}, {'tags': '요리'}, {'tags': [3]},
    {'tags': ['']}, {'body': 'a' * 20001}, {'title': 'a' * 201},
])
def test_reject_invalid_post_without_writing(client, db, patch):
    data = post_data() | patch
    response = client.post('/api/posts', json=data)
    assert response.status_code == 400
    assert 'error' in response.json
    assert db.posts.count_documents({}) == 0


@pytest.mark.parametrize('payload', [[], None, 'text', 42])
def test_reject_non_object_json(client, payload):
    assert client.post('/api/posts', json=payload).status_code == 400


def test_malformed_json_and_content_type(client):
    assert client.post('/api/posts', data='{', content_type='application/json').status_code == 400
    assert client.post('/api/posts', data='hello').status_code == 400


def test_id_validation_and_missing_post(client):
    for path in ['/api/posts/bad', '/api/posts/bad/comments']:
        response = client.get(path) if not path.endswith('comments') else client.post(
            path, json={'author': 'a', 'body': 'b'})
        assert response.status_code == 400
    missing = str(ObjectId())
    assert client.get(f'/api/posts/{missing}').status_code == 404
    assert client.post(f'/api/posts/{missing}/comments', json={'author': 'a', 'body': 'b'}).status_code == 404


def test_invalid_comment_does_not_change_post(client, db):
    post = client.post('/api/posts', json=post_data()).json
    assert client.post(f"/api/posts/{post['id']}/comments", json={'body': ' '}).status_code == 400
    assert db.posts.find_one()['comments'] == []


def test_database_error_is_safe_json(client, db, monkeypatch):
    def fail(*args, **kwargs):
        raise ConnectionFailure('mongodb+srv://secret:password@example')
    monkeypatch.setattr(db.posts, 'find', fail)
    response = client.get('/api/posts')
    assert response.status_code == 503
    assert 'password' not in response.get_data(as_text=True)


def test_seed_is_idempotent_and_preserves_edits(db):
    assert seed_posts(db) == 30
    assert db.posts.count_documents({}) == 30
    assert db.posts.count_documents({'comments.0': {'$exists': True}}) == 30
    first = db.posts.find_one()
    db.posts.update_one({'_id': first['_id']}, {'$set': {'title': '수정한 제목'}})
    assert seed_posts(db) == 0
    assert db.posts.count_documents({}) == 30
    assert db.posts.find_one({'_id': first['_id']})['title'] == '수정한 제목'
