import hashlib
import json
import logging
import math
from uuid import uuid4

from pymongo.errors import PyMongoError

from app.llm import AIError, token_encoding
from app.posts import object_id

logger = logging.getLogger(__name__)


def to_document(post):
    comments = '\n'.join(f"{c['author']}: {c['body']}" for c in post['comments']) or '(댓글 없음)'
    return (f"[제목]\n{post['title']}\n[본문]\n{post['body']}\n"
            f"[태그]\n{', '.join(post['tags'])}\n[댓글]\n{comments}")


def split_document(text, size=500, overlap=100):
    if not 0 <= overlap < size:
        raise ValueError('0 <= overlap < size 이어야 합니다.')
    encoding = token_encoding()

    def prefix_length(value, budget):
        low, high = 0, len(value)
        while low < high:
            middle = (low + high + 1) // 2
            if len(encoding.encode(value[:middle], disallowed_special=())) <= budget:
                low = middle
            else:
                high = middle - 1
        # BPE 토큰 수는 엄밀하게 단조 증가하지 않으므로 실제 선택 결과를 검사한다.
        while low and len(encoding.encode(value[:low], disallowed_special=())) > budget:
            low -= 1
        return low

    chunks = []
    start = 0
    while start < len(text):
        length = prefix_length(text[start:], size)
        if not length:
            raise ValueError('chunk size가 한 문자를 담기에 너무 작습니다.')
        end = start + length
        chunks.append(text[start:end])
        if end == len(text):
            break
        # 문자열 경계에서 잘라 한글·이모지의 바이트가 나뉘지 않도록 한다.
        suffix = prefix_length(text[start:end][::-1], overlap)
        next_start = max(start + 1, end - suffix)
        while next_start < end and len(encoding.encode(text[next_start:end], disallowed_special=())) > overlap:
            next_start += 1
        start = next_start
    return chunks


def active_chunks(db, post_id):
    """검색에서도 posts.index_version과 일치하는 chunk만 사용해야 한다."""
    identifier = object_id(post_id)
    post = db.posts.find_one({'_id': identifier}, {'index_version': 1})
    version = post.get('index_version') if post else None
    return db.post_chunks.find({'post_id': identifier, 'source_version': version}) if version else iter(())


def index_post(db, post_id, ai, *, force=False):
    identifier = object_id(post_id)
    post = db.posts.find_one({'_id': identifier})
    if post is None:
        return {'status': 'missing'}
    generation = uuid4().hex
    revision = post.get('content_revision', 0)
    condition = {'_id': identifier, 'index_version': post.get('index_version'),
                 'content_revision': revision if 'content_revision' in post else {'$exists': False}}
    try:
        document = to_document(post)
        digest = hashlib.sha256(json.dumps([document, ai.embedding_model, ai.dimensions, 500, 100],
                                          ensure_ascii=False).encode()).hexdigest()
        if not force and post.get('index_hash') == digest and post.get('index_status') == 'ready':
            if post.get('index_chunk_count', 0) > 0 and db.post_chunks.count_documents({
                'post_id': identifier, 'source_version': post.get('index_version'),
            }) == post['index_chunk_count']:
                return {'status': 'skipped'}
        chunks = split_document(document)
        embeddings = ai.embed(chunks)
        if not isinstance(embeddings, list) or len(embeddings) != len(chunks) or any(
            not isinstance(vector, list) or len(vector) != ai.dimensions
            or any(not isinstance(v, (int, float)) or not math.isfinite(v) for v in vector)
            for vector in embeddings
        ):
            raise AIError('Embedding 응답의 개수·차원·숫자 형식이 올바르지 않습니다.')
        db.post_chunks.insert_many([
            dict(post_id=identifier, chunk_index=i, text=text, embedding=embedding,
                 source_version=generation, embedding_model=ai.embedding_model)
            for i, (text, embedding) in enumerate(zip(chunks, embeddings))
        ])
        result = db.posts.update_one(condition, {'$set': {
            'index_status': 'ready', 'index_version': generation, 'index_hash': digest,
            'index_error': None, 'index_chunk_count': len(chunks),
        }})
        if not result.matched_count:
            db.post_chunks.delete_many({'post_id': identifier, 'source_version': generation})
            return {'status': 'pending', 'warning': '처리 중 글이 변경되어 최신 내용의 재색인이 필요합니다.'}
    except (AIError, PyMongoError, ValueError) as error:
        logger.warning('Indexing failed: %s', type(error).__name__)
        try:
            latest = db.posts.find_one({'_id': identifier}, {'index_version': 1})
            if latest and latest.get('index_version') == generation:
                # 저장 응답만 유실된 경우 활성화가 완료된 chunk를 삭제하지 않는다.
                return {'status': 'ready', 'chunks': len(chunks)}
            db.post_chunks.delete_many({'post_id': identifier, 'source_version': generation})
            db.posts.update_one(condition, {'$set': {'index_status': 'failed', 'index_error': type(error).__name__}})
        except PyMongoError:
            # 활성 버전을 확인할 수 없으면 신규 chunk를 보존하고 재색인으로 복구한다.
            logger.warning('Could not confirm publication; preserving staged chunks')
        return {'status': 'failed', 'warning': '저장은 완료했지만 AI 검색 반영에 실패했습니다. 재색인이 필요합니다.'}
    # 활성 전환 후 정리 실패는 원본 저장·새 색인 성공을 취소하지 않는다.
    if post.get('index_version'):
        try:
            db.post_chunks.delete_many({'post_id': identifier, 'source_version': post['index_version']})
        except PyMongoError:
            logger.warning('Inactive chunk cleanup failed')
    return {'status': 'ready', 'chunks': len(chunks)}
