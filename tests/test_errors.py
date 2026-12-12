import sys

import mongomock
import pytest
from bson import ObjectId
from werkzeug.exceptions import HTTPException

from app import create_app, posts
from app.errors import ValidationError, PostNotFoundError
from scripts import reindex


def test_common_validation_error_is_not_http_specific():
    with pytest.raises(ValidationError) as caught:
        posts.text_field({'title': ' '}, 'title', 200)
    assert not isinstance(caught.value, HTTPException)
    assert str(caught.value) == 'title: 1~200자의 문자열을 입력해 주세요.'
    with pytest.raises(ValidationError):
        posts.object_id('bad')


@pytest.mark.parametrize('operation', ['get_post', 'add_comment'])
def test_missing_post_raises_application_error(operation):
    db = mongomock.MongoClient().test
    args = (db, str(ObjectId()))
    if operation == 'add_comment':
        args += ({'author': 'a', 'body': 'b'},)
    with pytest.raises(PostNotFoundError) as caught:
        getattr(posts, operation)(*args)
    assert not isinstance(caught.value, HTTPException)
    assert str(caught.value) == '게시글을 찾을 수 없습니다.'


def test_flask_maps_application_errors_to_existing_json_contract():
    client = create_app({'TESTING': True}, database=mongomock.MongoClient().test).test_client()
    invalid = client.get('/api/posts/bad')
    assert invalid.status_code == 400
    assert invalid.json == {'error': {'code': 400, 'message': '올바른 게시글 ID가 아닙니다.'}}
    missing = client.get(f'/api/posts/{ObjectId()}')
    assert missing.status_code == 404
    assert missing.json == {'error': {'code': 404, 'message': '게시글을 찾을 수 없습니다.'}}
    # 잘못된 JSON 등의 HTTP 자체 오류 처리도 유지한다.
    assert client.post('/api/posts', data='{', content_type='application/json').status_code == 400


@pytest.mark.parametrize('post_id', ['bad', ''])
def test_cli_validates_id_before_connecting_without_traceback(monkeypatch, capsys, post_id):
    monkeypatch.setattr(sys, 'argv', ['reindex.py', '--post-id', post_id])
    def unexpected():
        raise AssertionError('ID 검증 전에 DB에 접속하면 안 된다')
    monkeypatch.setattr(reindex, 'connect_database', unexpected)
    assert reindex.main() == 1
    error = capsys.readouterr().err
    assert '올바른 게시글 ID가 아닙니다.' in error
    assert 'Traceback' not in error
