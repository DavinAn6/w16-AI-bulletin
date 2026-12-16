"""Agent tool 결과 → sources/related/max_score."""

from agent.evidence import Evidence


def candidate(post_id, title, score, snippet="snippet"):
    return {
        "post_id": post_id,
        "title": title,
        "score": score,
        "source_type": "post",
        "snippet": snippet,
        "comment_count": 3,
    }


def test_search_results_become_sources_and_related():
    evidence = Evidence()

    evidence.add(
        "search_posts",
        {"tag": "rag"},
        {
            "mode": "search",
            "count": 2,
            "results": [
                candidate("p1", "RAG 글", 0.82),
                candidate("p2", "청킹 글", 0.71),
            ],
        },
    )

    assert [source["post_id"] for source in evidence.sources] == ["p1", "p2"]
    assert [source["post_id"] for source in evidence.related] == ["p1", "p2"]
    assert evidence.sources[0]["score"] == 0.82
    assert evidence.sources[0]["comment_count"] == 3
    assert evidence.max_score == 0.82
    assert evidence.has_evidence is True


def test_search_without_scores_is_still_listing_evidence():
    evidence = Evidence()

    evidence.add(
        "search_posts",
        {"tag": "rag", "days": 7},
        {
            "mode": "browse",
            "count": 1,
            "results": [
                {
                    "post_id": "p1",
                    "title": "RAG 글",
                    "score": None,
                    "source_type": "post",
                    "snippet": "내용",
                }
            ],
        },
    )

    assert evidence.sources[0]["score"] == 0.0
    assert evidence.max_score == 0.0
    assert evidence.has_evidence is True


def test_get_post_becomes_source():
    evidence = Evidence()

    evidence.add(
        "get_post",
        {"post_id": "p1"},
        {
            "post": {
                "id": "p1",
                "title": "문맥 교환",
                "body": "가" * 200,
                "comments": [{"author": "a", "body": "댓글"}],
            }
        },
    )

    assert evidence.sources[0]["post_id"] == "p1"
    assert evidence.sources[0]["title"] == "문맥 교환"
    assert evidence.sources[0]["comment_count"] == 1
    assert evidence.sources[0]["snippet"] == "가" * 120
    assert evidence.max_score == 0.0


def test_summarize_thread_becomes_source():
    evidence = Evidence()

    evidence.add(
        "summarize_thread",
        {"post_id": "p1", "scope": "all"},
        {
            "post_id": "p1",
            "title": "RAG 글",
            "scope": "all",
            "summary": "요약 " * 100,
        },
    )

    assert evidence.sources[0]["post_id"] == "p1"
    assert len(evidence.sources[0]["snippet"]) <= 120
    assert evidence.sources[0]["snippet"].startswith("요약")


def test_weekly_report_is_evidence_without_sources():
    evidence = Evidence()

    evidence.add(
        "weekly_report",
        {"days": 7},
        {"days": 7, "post_count": 3, "comment_count": 5, "top_tags": []},
    )

    assert evidence.sources == []
    assert evidence.related == []
    assert evidence.has_evidence is True


def test_duplicate_tool_is_not_evidence():
    evidence = Evidence()

    evidence.add(
        "detect_duplicate",
        {"title": "t", "body": "b"},
        {"level": "none", "candidates": []},
    )

    assert evidence.has_evidence is False


def test_same_post_is_deduped():
    evidence = Evidence()
    result = {
        "mode": "search",
        "count": 1,
        "results": [candidate("p1", "RAG 글", 0.82)],
    }

    evidence.add("search_posts", {"query": "RAG"}, result)
    evidence.add("search_posts", {"query": "rag"}, result)

    assert [source["post_id"] for source in evidence.sources] == ["p1"]
    assert [source["post_id"] for source in evidence.related] == ["p1"]


def test_compose_draft_is_task_artifact_evidence():
    evidence = Evidence()

    evidence.add(
        "compose_draft",
        {"topic": "RAG"},
        {"title": "초안", "body": "본문", "tags": ["rag"]},
    )

    assert evidence.sources == []
    assert evidence.related == []
    assert evidence.has_evidence is True
