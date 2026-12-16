"""실제 Atlas와 OpenAI를 사용하는 Agent 통합 평가. API 비용이 발생한다."""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import create_app
from app.db import connect_database
from app.llm import AIService
from app.retrieval import MIN_SCORE, TOP_K

SEED = '5eed00000000000000000001'
DRAFT = '전자레인지 없이 프라이팬 하나로 만들 수 있는 간단한 저녁 메뉴가 궁금한데 새 글로 올려도 될까요?'
CASES = [
    ('board_question', {'message': '전자레인지 없이 프라이팬 하나로 만들 수 있는 간단한 요리 글을 찾아줘'}),
    ('board_question', {'message': '제주도 여행에서 묵을 바다 전망 숙소와 현재 숙박 요금을 추천해 줘.'}),
    ('duplicate_check', {'message': DRAFT}),
    ('writing_help', {'message': '수건을 실내에서 말리면 냄새가 나는데 이 질문의 제목과 태그를 추천해줘'}),
    ('comment_summary', {'message': '이 게시글의 댓글 흐름을 정리해줘', 'post_id': SEED}),
]


def check(number, result, log):
    used = result.get('used_tools', [])
    refs = {ref['post_id'] for ref in result.get('references', [])}
    suggestion = result.get('suggestion') or {}
    if not (log and result.get('termination_reason') == 'completed' and result.get('answer')
            and result.get('request_type') == CASES[number - 1][0] and not result['errors']
            and 1 <= len(used) <= 5 and used == [s['tool'] for s in log['steps']]
            and all(s['success'] for s in log['steps'])):
        return False
    if number == 1:
        return 'rag_answer' in used and SEED in refs and not result['insufficient_evidence']
    if number == 2:
        return 'rag_answer' in used and result['insufficient_evidence'] and not refs
    if number == 5:
        return 'summarize_thread' in used and log['steps'][0]['arguments']['post_id'] == SEED
    if not (suggestion.get('title') and suggestion.get('tags') and 'suggest_tags' in used):
        return False
    if number == 4:
        return bool({'수건', '세탁', '실내건조'}.intersection(suggestion['tags']))
    return (SEED in refs and used[:3] == ['rag_search', 'get_post', 'suggest_tags']
            and suggestion['duplicate'] in ('high', 'medium')
            and suggestion['action'] in ('create_post', 'comment'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--case', type=int, choices=range(1, 6))
    args = parser.parse_args()
    suffix = f'-{args.case}' if args.case else ''
    destination = args.output or ROOT / f'docs/agent-evaluation{suffix}.json'
    mongo, db = connect_database()
    try:
        ai = AIService()
        web = create_app(database=db, ai=ai).test_client()
        seeds = list(db.posts.find({'seed_key': {'$regex': '^living-qa-v1-'}}, {'comments': 1, 'index_status': 1}))
        report = dict(model=ai.model, embedding_model=ai.embedding_model, dimensions=ai.dimensions,
                      top_k=TOP_K, min_score=MIN_SCORE, chunk_tokens=500, overlap=100,
                      seeds=len(seeds), ready=sum(s['index_status'] == 'ready' for s in seeds),
                      comments=sum(len(s['comments']) for s in seeds), cases=[])
        if report['ready'] < 30:
            raise RuntimeError('Ready seed posts required: 30')
        for n, (kind, payload) in enumerate(CASES, 1):
            if args.case and n != args.case:
                continue
            started = monotonic()
            timestamp = datetime.now(timezone(timedelta(hours=9))).isoformat(timespec='seconds')
            response = web.post('/api/agent/run', json=payload)
            elapsed = round(monotonic() - started, 2)
            result = response.get_json()
            log = db.ai_runs.find_one({'run_id': result['run_id']}) if 'run_id' in result else None
            passed = response.status_code == 200 and check(n, result, log)
            report['cases'].append(dict(number=n, executed_at=timestamp, expected=kind, input=payload,
                                        seconds=elapsed, status=response.status_code, result=result,
                                        log_verified=bool(log), passed=passed))
            destination.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
            print(n, passed, elapsed, result.get('used_tools'), result.get('termination_reason'), flush=True)
        return 0 if all(c['passed'] for c in report['cases']) else 1
    finally:
        mongo.close()


if __name__ == '__main__':
    raise SystemExit(main())
