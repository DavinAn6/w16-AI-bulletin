"""선택 실행. 실제 Agent와 Atlas 임시 DB 저장을 확인한다. API 비용 발생."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from threading import Thread
from uuid import uuid4

from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.evaluate_agent import DRAFT, check
from app import create_app
from app.db import connect_database
from app.llm import AIService


def main():
    mongo, db = connect_database()
    name = 'living_qa_test_' + uuid4().hex[:16]
    temporary = mongo[name]
    ai = AIService()
    board = create_app(database=db, ai=ai)
    isolated = create_app(database=temporary, ai=ai)

    def dispatch(environ, start_response):
        # Agent는 기존 검색 인덱스를 사용하고 글 저장·재조회만 임시 DB에서 처리한다.
        target = isolated if environ['PATH_INFO'].startswith('/api/posts') else board
        return target(environ, start_response)

    try:
        with make_server('127.0.0.1', 0, dispatch) as server, sync_playwright() as pw:
            Thread(target=server.serve_forever, daemon=True).start()
            browser = pw.chromium.launch(channel='msedge', headless=True)
            page = browser.new_page(viewport={'width': 390, 'height': 844})
            page.set_default_timeout(75000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://127.0.0.1:{server.server_port}/#write')
            title = '저녁 메뉴 질문'
            page.fill('#post-title', title)
            page.fill('#post-author', '통합시연')
            page.fill('#post-body', DRAFT)
            with page.expect_response('**/api/agent/run') as review:
                page.click('#review')
            result = review.value.json()
            log = db.ai_runs.find_one({'run_id': result['run_id']})
            assert check(3, result, log), result.get('termination_reason')
            page.wait_for_selector('#review-result')
            assert page.input_value('#post-title') == title
            assert 'get_post' in page.inner_text('#review-tools')
            assert page.locator('#review-links a').count() > 0
            page.get_by_text('제목 적용', exact=True).click()
            page.locator('#review-options button').nth(1).click()
            with page.expect_response('**/api/posts') as saved:
                page.click('#post-form button[type=submit]')
            assert saved.value.status == 201
            page.wait_for_selector('#comment-form')
            post = temporary.posts.find_one()
            assert post['title'] == result['suggestion']['title'] == page.inner_text('#detail-title')
            assert post['tags'] == result['suggestion']['tags'][:1] and post['body'] == DRAFT
            assert not errors
            report = dict(at=datetime.now(timezone.utc).isoformat(), draft=DRAFT, title=title, result=result,
                          status=saved.value.status, saved_title=post['title'], saved_tags=post['tags'],
                          index_status=post['index_status'], log_verified=True)
            browser.close()
            server.shutdown()
    finally:
        mongo.drop_database(name)
        mongo.close()
    (ROOT / 'docs/agent-browser.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n',
                                                   encoding='utf8')
    print('Edge live review, save and detail passed. Temporary DB removed.')


if __name__ == '__main__':
    main()
