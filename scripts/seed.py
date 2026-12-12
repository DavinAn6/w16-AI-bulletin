"""프로젝트 루트에서 python scripts/seed.py로 실행한다."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bson import ObjectId
from pymongo.errors import PyMongoError

from app.db import connect_database
from app.posts import post_fields
from app.errors import ValidationError


def seed_posts(db):
    entries = json.loads((ROOT / 'data' / 'seed_posts.json').read_text(encoding='utf-8'))
    inserted = 0
    for index, entry in enumerate(entries, start=1):
        # 고정 ID와 insert-only 갱신으로 재실행 및 동시 실행 때 기존 글을 보존한다.
        identifier = ObjectId(f'5eed000000000000{index:08x}')
        created = datetime(2026, 12, 1, 9, tzinfo=timezone.utc) + timedelta(hours=index)
        post = post_fields(dict(title=entry['title'], body=entry['body'], tags=entry['tags'],
                                author=f'자취생{index:02d}'))
        post.update(comments=[dict(author=f'이웃{n:02d}', body=reply,
                                   created_at=created + timedelta(minutes=n * 15))
                              for n, reply in enumerate(entry['replies'], start=1)],
                    created_at=created, updated_at=created + timedelta(minutes=len(entry['replies']) * 15),
                    index_status='pending', seed_key=f'living-qa-v1-{index:02d}')
        result = db.posts.update_one({'_id': identifier}, {'$setOnInsert': post}, upsert=True)
        inserted += result.upserted_id is not None
    return inserted


if __name__ == '__main__':
    client = None
    try:
        client, db = connect_database()
        client.admin.command('ping')
        inserted = seed_posts(db)
        total = db.posts.count_documents({'seed_key': {'$regex': '^living-qa-v1-'}})
        print(f'Seed complete: inserted={inserted}, seed_total={total}')
    except (PyMongoError, RuntimeError, ValidationError) as error:
        print(f'Seed failed: {type(error).__name__}. Check credentials and Atlas network access.', file=sys.stderr)
        sys.exit(1)
    finally:
        if client is not None:
            client.close()
