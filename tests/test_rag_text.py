"""문서 변환과 청킹 (텍스트 계층)."""

from rag.chunker import chunk_text
from rag.document import build_comment_text, build_post_text
from rag.text import strip_fences


def test_strip_fences_json():
    assert strip_fences('```json\n[{"a": 1}]\n```') == '[{"a": 1}]'


def test_strip_fences_plain():
    assert strip_fences('[{"a": 1}]') == '[{"a": 1}]'


def make_post(**overrides):
    post = {
        "title": "문맥 교환 비용",
        "body": "본문입니다.",
        "tags": ["os", "thread"],
        "comments": [],
    }
    post.update(overrides)
    return post


def test_build_post_text_includes_title_tags_body():
    text = build_post_text(make_post())
    assert "문맥 교환 비용" in text
    assert "os" in text and "thread" in text
    assert "본문입니다." in text


def test_build_comment_text_includes_post_context():
    text = build_comment_text(
        make_post(),
        {"id": "c1", "author": "student02", "body": "캐시와 TLB 때문입니다. 비용이 큽니다."},
    )
    assert "문맥 교환 비용" in text
    assert "student02" in text
    assert "캐시와 TLB" in text


def test_build_comment_text_skips_short_comment():
    assert build_comment_text(make_post(), {"author": "a", "body": "저도요"}) is None


def test_chunk_short_text_returns_single_chunk():
    assert chunk_text("짧은 글입니다.", target=500) == ["짧은 글입니다."]


def test_chunk_empty_returns_empty():
    assert chunk_text("") == []
    assert chunk_text("   ") == []


def test_chunk_long_text_is_bounded():
    text = " ".join(f"{i}번째 문장입니다." for i in range(200))
    chunks = chunk_text(text, target=500, max_len=700, overlap=1)
    assert len(chunks) > 1
    assert all(0 < len(c) <= 700 for c in chunks)


def test_chunk_overlaps_last_sentence():
    text = " ".join(f"{i}번째 문장입니다." for i in range(80))
    chunks = chunk_text(text, target=200, max_len=400, overlap=1)
    assert len(chunks) >= 2
    last_sentence = chunks[0].split("\n")[-1]
    assert chunks[1].startswith(last_sentence)
