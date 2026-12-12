"""전체/실패 게시글 재색인 및 Atlas Vector Search 인덱스 준비."""
import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pymongo import ASCENDING
from pymongo.errors import PyMongoError
from pymongo.operations import SearchIndexModel

from app.db import connect_database, load_settings
from app.indexing import index_post
from app.llm import AIError, AIService
from app.errors import ValidationError
from app.posts import object_id


def ensure_vector_index(db, name, dimensions, wait_seconds):
    db.post_chunks.create_index([('post_id', ASCENDING), ('source_version', ASCENDING), ('chunk_index', ASCENDING)])
    definition = {'fields': [
        {'type': 'vector', 'path': 'embedding', 'numDimensions': dimensions, 'similarity': 'cosine'},
        {'type': 'filter', 'path': 'post_id'},
        {'type': 'filter', 'path': 'source_version'},
    ]}
    existing = list(db.post_chunks.list_search_indexes(name))
    if existing:
        if existing[0].get('latestDefinition') != definition:
            raise AIError('기존 벡터 인덱스 정의가 다릅니다. 이름 또는 설정을 확인해 주세요.', 503)
    else:
        db.post_chunks.create_search_index(SearchIndexModel(name=name, type='vectorSearch', definition=definition))
    deadline = time.monotonic() + wait_seconds
    while True:
        indexes = list(db.post_chunks.list_search_indexes(name))
        if indexes and indexes[0].get('queryable') and indexes[0].get('status') == 'READY':
            print('Vector index: READY', flush=True)
            return True
        if indexes and indexes[0].get('status') == 'FAILED':
            raise AIError('Atlas 벡터 인덱스 생성에 실패했습니다. Atlas 화면에서 상태를 확인해 주세요.')
        if time.monotonic() >= deadline:
            print('Vector index: BUILDING (run again to check)', flush=True)
            return False
        time.sleep(3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--failed-only', action='store_true', help='failed/pending 글만 처리')
    parser.add_argument('--post-id', help='특정 게시글만 처리')
    parser.add_argument('--force', action='store_true', help='변경 없는 글도 유료 API로 다시 처리')
    parser.add_argument('--wait-seconds', type=int, default=120, help='벡터 인덱스 준비 대기 상한')
    args = parser.parse_args()
    client = None
    try:
        query = {'index_status': {'$in': ['failed', 'pending']}} if args.failed_only else {}
        if args.post_id is not None:
            query['_id'] = object_id(args.post_id)
        client, db = connect_database()
        ai = AIService()
        counts = Counter()
        for post in db.posts.find(query, {'_id': 1}):
            result = index_post(db, str(post['_id']), ai, force=args.force)
            counts[result['status']] += 1
            print(f"Post {post['_id']}: {result['status']}", flush=True)
        print('Index results: ' + json.dumps(dict(counts)), flush=True)
        ready = ensure_vector_index(db, load_settings().get('VECTOR_INDEX_NAME') or 'post_chunks_vector',
                                    ai.dimensions, max(0, args.wait_seconds))
        return 0 if ready and not counts['failed'] and not counts['pending'] else 1
    except ValidationError as error:
        print(f'Reindex failed: {error}', file=sys.stderr)
        return 1
    except (AIError, PyMongoError, RuntimeError, ValueError) as error:
        print('Reindex failed: ' + type(error).__name__ + '. Check AI settings, Atlas access and index permissions.', file=sys.stderr)
        return 1
    finally:
        if client is not None:
            client.close()


if __name__ == '__main__':
    raise SystemExit(main())
