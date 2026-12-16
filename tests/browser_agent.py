"""선택 실행용 Edge 시연. 외부 API 없이 Flask와 실제 stdio MCP를 사용한다."""
import sys
from pathlib import Path
from threading import Thread
from unittest.mock import patch

import mongomock
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import create_app, rag, retrieval
from app.mcp import client
from scripts.seed import seed_posts
from test_agent import FakeAI, ID


def check():
    db = mongomock.MongoClient(tz_aware=True).test
    seed_posts(db)
    ai = FakeAI()
    ai.kind = 'board_question'
    web = create_app({'TESTING': True}, database=db, ai=ai)
    connect = client.connect
    fixture = Path(__file__).with_name('mcp_fixture_server.py')
    with make_server('127.0.0.1', 0, web) as server, sync_playwright() as pw, (
        patch.object(client, 'connect', lambda: connect(fixture))
    ), patch.object(retrieval, 'search_chunks', return_value=[dict(post_id=ID, title='요리', score=.9)]), (
        patch.object(rag, 'ask', return_value=rag.insufficient())
    ):
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page(viewport={'width': 390, 'height': 844})
        page.set_default_timeout(75000)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(f'http://127.0.0.1:{server.server_port}/#write')
        page.fill('#post-title', '저녁 질문')
        page.fill('#post-body', '전자레인지 없이 프라이팬 하나로 만들 수 있는 간단한 저녁 메뉴가 궁금한데 새 글로 올려도 될까요?')
        page.fill('#post-author', '테스트')
        page.click('#review')
        page.wait_for_selector('#review-result')
        assert 'get_post' in page.inner_text('#review-tools'), page.inner_text('#review-result')
        assert page.input_value('#post-title') == '저녁 질문'
        page.get_by_text('제목 적용', exact=True).click()
        page.locator('#review-options button').nth(1).click()
        assert page.input_value('#post-tags')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.click('#post-form button[type=submit]')
        page.wait_for_selector('#detail-title')
        page.wait_for_function("document.querySelector('#detail-title').textContent === '프라이팬 저녁 추천'")
        assert db.posts.count_documents({}) == 31
        page.fill('#comment-author', '이웃')
        page.fill('#comment-body', '볶음밥을 추천해요.')
        page.click('#comment-form button[type=submit]')
        page.wait_for_selector('#comments .comment')
        assert '볶음밥' in page.inner_text('#comments')
        page.click('#summarize-post')
        page.wait_for_selector('#summary-result')
        assert '댓글 요약 결과' in page.inner_text('#summary-text')
        page.click('#detail-view .back-link')
        page.wait_for_selector('#post-list .post-link')
        assert page.locator('#post-list .post-link').count() == 31
        page.locator('#post-list .post-link').first.click()
        page.wait_for_selector('#comments .comment')
        assert page.is_hidden('#summary-result')
        page.click('a[href="#assistant"]')
        page.fill('#ai-question', '여행지 숙소를 추천해줘')
        page.click('#assistant-submit')
        page.wait_for_selector('#assistant-result')
        assert 'rag_answer' in page.inner_text('#assistant-tools')
        assert '근거 부족' in page.inner_text('#assistant-evidence-status')
        assert not errors, errors
        browser.close()
        server.shutdown()
        print('Edge offline review, save and assistant passed')


if __name__ == '__main__':
    check()
