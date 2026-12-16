"""실제 API로 검색·답변을 검증하고 결과를 JSON으로 저장한다."""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from importlib.metadata import version

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db import connect_database
from app.llm import AIService, AIError
from app.rag import answer_question, CONTEXT_TOKENS
from app.retrieval import BoardRetriever, TOP_K, MIN_SCORE

CASES = [
    {'question': '전자레인지 없이 프라이팬 하나로 만들 수 있는 간단한 저녁 메뉴와 방법을 알려줘.',
     'expected_insufficient': False, 'expected_posts': ['5eed00000000000000000001', '5eed00000000000000000003']},
    {'question': '실내에서 말린 수건에 냄새가 나요. 섬유유연제를 더 넣어야 할까요?',
     'expected_insufficient': False, 'expected_posts': ['5eed0000000000000000000b', '5eed0000000000000000000c', '5eed0000000000000000000d']},
    {'question': '택배 상자를 버리기 전에 송장과 테이프를 어떻게 정리하나요?',
     'expected_insufficient': False, 'expected_posts': ['5eed00000000000000000016']},
    {'question': '제주도 여행에서 묵을 바다 전망 숙소와 현재 숙박 요금을 추천해 줘.',
     'expected_insufficient': True, 'expected_posts': []},
    {'question': '이 게시판에서 좋아요가 가장 많은 글의 제목과 정확한 좋아요 수를 알려줘.',
     'expected_insufficient': True, 'expected_posts': []},
]


def main():
    parser = argparse.ArgumentParser(description='실제 OpenAI·Atlas RAG 평가 (API 비용 발생)')
    parser.add_argument('--output', default=str(ROOT / 'docs' / 'rag-langchain-evaluation.json'))
    args = parser.parse_args()
    mongo, db = connect_database()
    try:
        ai = AIService()
        report = {'executed_at': datetime.now(timezone(timedelta(hours=9))).isoformat(),
                  'implementation': 'langchain', 'langchain_core_version': version('langchain-core'),
                  'langchain_openai_version': version('langchain-openai'),
                  'model': ai.model, 'embedding_model': ai.embedding_model, 'dimensions': ai.dimensions,
                  'top_k': TOP_K, 'min_score': MIN_SCORE, 'context_tokens': CONTEXT_TOKENS,
                  'chunk_tokens': 500, 'chunk_overlap': 100, 'cases': []}
        for case in CASES:
            record = dict(case)
            try:
                documents = BoardRetriever(db=db, ai=ai).invoke(case['question'])
                hits = [dict(document.metadata, text=document.page_content) for document in documents]
                record['retrieved'] = hits
                record['result'] = answer_question(case['question'], ai, hits)
                used = {r['post_id'] for r in record['result']['references']}
                record['passed'] = (
                    record['result']['insufficient_evidence'] == case['expected_insufficient']
                    and (case['expected_insufficient'] or bool(used.intersection(case['expected_posts'])))
                )
            except Exception as error:
                # 실제 예외 메시지에는 접속 정보가 포함될 수 있다.
                record.update(error_type=type(error).__name__, passed=False)
                if isinstance(error, AIError):
                    record['error_message'] = str(error)
            report['cases'].append(record)
            print(f"Case {len(report['cases'])}: {'PASS' if record['passed'] else 'FAIL'}", flush=True)
        destination = Path(args.output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f"Passed {sum(c['passed'] for c in report['cases'])}/{len(CASES)}; report saved.")
        return 0 if all(c['passed'] for c in report['cases']) else 1
    finally:
        mongo.close()


if __name__ == '__main__':
    raise SystemExit(main())
