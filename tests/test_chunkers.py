"""Chunking strategy experiments: fixed, semantic, hierarchical, sentence."""

from rag.chunker import hard_split, split_sentences
from rag.chunkers import fixed_chunks, hierarchical_chunks, semantic_chunks


def test_split_sentences_and_hard_split():
    assert split_sentences("첫 문장입니다. 둘째 문장이에요!\n\n새 문단?") == [
        "첫 문장입니다.",
        "둘째 문장이에요!",
        "새 문단?",
    ]
    assert hard_split("0123456789", 4) == ["0123", "4567", "89"]


def test_fixed_chunks_overlap_by_characters():
    assert fixed_chunks("0123456789", size=5, overlap=2) == [
        "01234",
        "34567",
        "6789",
    ]
    assert fixed_chunks("", size=5, overlap=2) == []
    assert fixed_chunks("abc", size=5, overlap=2) == ["abc"]


def test_semantic_chunks_splits_at_topic_boundary():
    sentences = [
        "사과는 빨간 과일이다.",
        "바나나는 노란 과일이다.",
        "주식은 회사의 지분이다.",
        "채권은 회사의 빚이다.",
    ]
    vectors = {
        sentences[0]: [1.0, 0.0],
        sentences[1]: [1.0, 0.0],
        sentences[2]: [0.0, 1.0],
        sentences[3]: [0.0, 1.0],
    }

    def fake_embed(texts):
        return [vectors[text] for text in texts]

    chunks = semantic_chunks(
        "\n".join(sentences),
        target=40,
        max_len=80,
        min_size=10,
        threshold=0.5,
        overlap=0,
        embed_fn=fake_embed,
    )

    assert chunks == [
        "사과는 빨간 과일이다.\n바나나는 노란 과일이다.",
        "주식은 회사의 지분이다.\n채권은 회사의 빚이다.",
    ]


def test_semantic_chunks_respects_max_len():
    sentences = [f"문장 {index} " + "가" * 40 + "입니다." for index in range(6)]

    def fake_embed(texts):
        return [[1.0, 0.0] for _ in texts]

    chunks = semantic_chunks(
        "\n".join(sentences),
        target=50,
        max_len=120,
        min_size=10,
        threshold=0.1,
        overlap=0,
        embed_fn=fake_embed,
    )

    assert chunks
    assert all(len(chunk) <= 120 for chunk in chunks)


def test_semantic_chunks_short_text_is_one_chunk():
    calls = []

    def fake_embed(texts):
        calls.append(texts)
        return [[1.0, 0.0] for _ in texts]

    assert semantic_chunks(
        "짧은 글입니다.",
        target=500,
        embed_fn=fake_embed,
    ) == ["짧은 글입니다."]
    assert calls == []


def test_hierarchical_chunks_maps_children_to_parents():
    sentences = [f"{index}번 문장은 " + "내용 " * 12 + "입니다." for index in range(8)]
    text = "\n".join(sentences)

    result = hierarchical_chunks(
        text,
        child_target=80,
        child_max=120,
        child_overlap=0,
        parent_target=200,
        parent_max=260,
    )

    assert result["parents"]
    assert result["children"]
    assert all(len(parent) <= 260 for parent in result["parents"])
    assert all(len(child["text"]) <= 120 for child in result["children"])
    for child in result["children"]:
        parent = result["parents"][child["parent_index"]]
        assert child["text"] in parent
