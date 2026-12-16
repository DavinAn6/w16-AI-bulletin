import asyncio
import json
import logging

import mongomock
import pytest
from pymongo.errors import ConnectionFailure

from app import posts, retrieval
from app.llm import AIError
from app.mcp.tools import ToolService
from scripts.check_mcp import check


@pytest.fixture
def setup():
    db = mongomock.MongoClient(tz_aware=True).test
    post = posts.create_post(db, {'title': '수건 냄새', 'body': '실내 건조', 'author': 'a',
                                  'tags': ['세탁', '수건']})
    class AI:
        model = 'fake'
        def generate_text(self, instructions, text, *, max_output_tokens):
            return '요약 결과'
    return db, post, ToolService(lambda: db, AI)


@pytest.mark.parametrize('name,args', [
    ('get_post', {'post_id': 'bad'}), ('get_post', {'post_id': '0' * 24, 'extra': 1}),
    ('search_posts', {'keyword': ' '}), ('search_posts', {'limit': True}),
    ('search_posts', {'limit': 51}), ('search_posts', {'limit': 1.5}),
    ('search_posts', {'date_from': 'yesterday'}),
    ('search_posts', {'date_from': '2026-12-02', 'date_to': '2026-12-01'}),
    ('search_posts', {'tags': [' ']}), ('suggest_tags', {'title': ' ', 'body': 'b'}),
    ('suggest_tags', {'title': 't', 'body': 'b', 'existing_tags': [' ']}),
    ('summarize_thread', {}), ('unknown', {}),
])
def test_invalid_before_connections(name, args):
    def unavailable():
        pytest.fail('validation must precede database and AI')
    assert ToolService(unavailable, unavailable).call(name, args)['error']['code'] == 'invalid_input'


def test_search_filters_and_literal_keyword(setup):
    db, post, service = setup
    assert service.call('search_posts', {'keyword': '수건', 'tags': ['세탁', '수건']})['data']['posts'][0]['id'] == post['id']
    assert service.call('search_posts', {'keyword': '.*'})['data']['posts'] == []
    assert service.call('search_posts', {'tags': ['없는 태그']})['data']['posts'] == []
    assert service.call('search_posts', {'date_to': '2000-01-01'})['data']['posts'] == []
    assert service.call('search_posts', {'date_from': post['created_at'], 'date_to': post['created_at']})['data']['posts']


def test_supplied_candidates_use_database_tags_without_ai(setup):
    db, post, service = setup
    service.ai_provider = lambda: pytest.fail('후보 재사용 시 AI 호출 금지')
    args = dict(title='수건', body='건조', existing_tags=['수건'])
    candidate = dict(post_id=post['id'], score=.9)
    result = service.call('suggest_tags', dict(args, candidates=[candidate]))
    assert result['data']['tags'] == ['세탁']
    for invalid in [dict(candidate, score=1.1), dict(candidate, score=float('nan')),
                    dict(candidate, post_id='invalid'), dict(candidate, tags=['임의 태그'])]:
        assert service.call('suggest_tags', dict(args, candidates=[invalid]))['error']['code'] == 'invalid_input'


def test_tags_deduplicate_posts_threshold_and_existing(setup, monkeypatch):
    db, post, service = setup
    other = posts.create_post(db, {'title': '다른 글', 'body': '내용', 'author': 'a', 'tags': ['건조']})
    monkeypatch.setattr(retrieval, 'search_chunks', lambda *a: [
        {'post_id': post['id'], 'score': .9}, {'post_id': post['id'], 'score': .8},
        {'post_id': other['id'], 'score': .5}])
    result = service.call('suggest_tags', {'title': '수건', 'body': '냄새', 'existing_tags': ['수건']})
    assert result['data']['tags'] == ['세탁']
    monkeypatch.setattr(retrieval, 'search_chunks', lambda *a: [])
    assert service.call('suggest_tags', {'title': 't', 'body': 'b'})['data']['tags'] == []


def test_tag_lookup_batches_posts_and_preserves_ranking(setup, monkeypatch):
    from unittest.mock import Mock

    db, post, service = setup
    other = posts.create_post(db, {'title': '건조', 'body': '내용', 'author': 'a', 'tags': ['세탁', '건조']})
    chunks = [{'post_id': other['id'], 'score': .95},
              {'post_id': post['id'], 'score': .8},
              {'post_id': post['id'], 'score': .7}]
    monkeypatch.setattr(retrieval, 'search_chunks', lambda *args: chunks)
    find = Mock(wraps=db.posts.find)
    monkeypatch.setattr(db.posts, 'find', find)
    args = {'title': '세탁', 'body': '질문'}
    result = service.call('suggest_tags', args)
    assert result['data']['tags'] == ['세탁', '건조', '수건']
    assert find.call_count == 1
    chunks.clear()
    assert service.call('suggest_tags', args)['data']['tags'] == []
    assert find.call_count == 1
    chunks.append({'post_id': '0' * 24, 'score': .9})
    assert service.call('suggest_tags', args)['error']['code'] == 'not_found'


def test_summary_reuses_cache(setup):
    db, post, service = setup
    assert service.call('summarize_thread', {'post_id': post['id']})['data']['cached'] is False
    assert service.call('summarize_thread', {'post_id': post['id']})['data']['cached'] is True


def test_errors_and_safe_logs(setup, caplog):
    db, post, service = setup
    caplog.set_level(logging.INFO, logger='board.mcp')
    assert service.call('get_post', {'post_id': '0' * 24})['error']['code'] == 'not_found'
    def broken():
        raise AIError('안전한 AI 안내', 503)
    service.ai_provider = broken
    assert service.call('summarize_thread', {'post_id': post['id']})['error']['code'] == 'ai_error'
    def disconnected():
        raise ConnectionFailure('secret database URI')
    service.database_provider = disconnected
    result = service.call('get_post', {'post_id': post['id']})
    assert result['error']['code'] == 'database_error'
    service.call('get_post', {'post_id': 'secret-invalid-value'})
    assert 'secret' not in caplog.text + str(result)
    record = json.loads(caplog.records[0].message)
    assert record['tool'] == 'get_post' and record['ok'] is False
    assert record['duration_ms'] >= 0 and record['arguments']['post_id'] == '0' * 24


def test_real_stdio_protocol_with_fixture():
    asyncio.run(check(offline=True))
