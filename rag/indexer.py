"""글/댓글 → 청크 → 임베딩 → chunks 저장.

index_post는 delete+insert라서 몇 번을 실행해도 안전하다(멱등).
submit()은 지금 동기 호출이지만, 나중에 큐 enqueue로 바뀔 지점이다.
"""

import config
import llm
import repo
from rag.chunker import chunk_text
from rag.document import build_comment_text, build_post_text


def _chunks_for(text, source_type, comment_id=None):
    return [
        {"text": piece, "source_type": source_type, "comment_id": comment_id}
        for piece in chunk_text(
            text,
            target=config.CHUNK_TARGET,
            max_len=config.CHUNK_MAX,
            overlap=config.CHUNK_OVERLAP,
        )
    ]


def build_chunks(post):
    chunks = _chunks_for(build_post_text(post), "post")
    for comment in post.get("comments") or []:
        text = build_comment_text(post, comment)
        if text is None:
            continue
        chunks.extend(_chunks_for(text, "comment", comment.get("id")))
    return chunks


def index_post(post_id):
    post = repo.get_post(post_id)
    if post is None:
        raise ValueError(f"post not found: {post_id}")

    chunks = build_chunks(post)
    vectors = llm.embed([c["text"] for c in chunks]) if chunks else []
    model = "mock" if config.MOCK_LLM else config.EMBED_MODEL

    for chunk, vector in zip(chunks, vectors):
        chunk["embedding"] = vector
        chunk["model"] = model

    repo.replace_chunks(post_id, chunks)
    return len(chunks)


def index_all(missing_only=False):
    post_ids = repo.list_post_ids()
    if missing_only:
        post_ids = [pid for pid in post_ids if repo.count_chunks(pid) == 0]
    return sum(index_post(pid) for pid in post_ids)


def submit(post_id):
    """지금은 동기. 나중에 queue.enqueue("index_post", post_id)로 바뀔 자리."""
    return index_post(post_id)
