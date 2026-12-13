"""검색된 글의 청크를 프롬프트 예산에 맞게 패키징한다.

- 대표 청크 + 앞뒤 window
- 1위 글이 확실하면 그 글에 집중
- 아니면 글마다 1청크
"""

import config
import repo


def window_chunks(
    chunks,
    best_index,
    source_type,
    comment_id,
    radius=None,
    max_chunks=None,
):
    radius = config.RAG_WINDOW if radius is None else radius
    max_chunks = config.RAG_MAX_CHUNKS if max_chunks is None else max_chunks

    candidates = [
        chunk
        for chunk in chunks
        if chunk["source_type"] == source_type
        and (source_type != "comment" or chunk["comment_id"] == comment_id)
    ]
    candidates.sort(key=lambda chunk: chunk["chunk_index"])

    position = next(
        (
            index
            for index, chunk in enumerate(candidates)
            if chunk["chunk_index"] == best_index
        ),
        None,
    )
    if position is None:
        return candidates[:max_chunks]

    start = max(0, position - radius)
    end = start + max_chunks
    if end > len(candidates):
        end = len(candidates)
        start = max(0, end - max_chunks)
    return candidates[start:end]


def _best_chunk(chunks, post):
    for chunk in chunks:
        if chunk["chunk_index"] == post.get("chunk_index"):
            return chunk
    return chunks[0] if chunks else None


def package_posts(posts, *, margin=None, budget=None, max_chunks=None, radius=None):
    if not posts:
        return []

    margin = config.RAG_MARGIN if margin is None else margin
    budget = config.RAG_BUDGET if budget is None else budget
    max_chunks = config.RAG_MAX_CHUNKS if max_chunks is None else max_chunks
    radius = config.RAG_WINDOW if radius is None else radius

    single = config.RAG_PACKAGING == "single"
    top_chunks = repo.chunks_for_post(posts[0]["post_id"])
    dominant = (
        len(posts) == 1
        or posts[0]["score"] - posts[1]["score"] >= margin
        or len(top_chunks) > 1
    )

    packaged = []
    used_chars = 0
    used_chunks = 0

    for index, post in enumerate(posts):
        if used_chunks >= max_chunks:
            break

        chunks = top_chunks if index == 0 else repo.chunks_for_post(post["post_id"])
        if not chunks:
            chunks = [
                {
                    "chunk_index": post.get("chunk_index", 0),
                    "text": post.get("text", ""),
                    "source_type": post.get("source_type", "post"),
                    "comment_id": post.get("comment_id"),
                }
            ]

        if single:
            selected = [_best_chunk(chunks, post)]
        elif dominant and index == 0:
            selected = window_chunks(
                chunks,
                post.get("chunk_index", 0),
                post.get("source_type", "post"),
                post.get("comment_id"),
                radius=radius,
                max_chunks=min(max_chunks, 3),
            )
        else:
            selected = [_best_chunk(chunks, post)]

        kept = []
        for chunk in selected:
            if not chunk:
                continue
            if used_chunks >= max_chunks:
                break
            if kept and used_chars + len(chunk["text"]) > budget:
                break
            kept.append(chunk)
            used_chars += len(chunk["text"])
            used_chunks += 1

        if not kept and selected and selected[0]:
            kept = [selected[0]]
            used_chars += len(selected[0]["text"])
            used_chunks += 1

        if kept:
            packaged.append({**post, "chunks": kept})

    return packaged
