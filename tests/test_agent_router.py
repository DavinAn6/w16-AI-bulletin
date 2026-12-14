"""RequestRouter: intent/draft → workflow/agent."""

import pytest

from agent.router import RequestRouter


def test_writing_check_routes_to_workflow():
    decision = RequestRouter().route(
        {
            "intent": "writing_check",
            "draft": {"title": "t", "body": "b"},
        }
    )

    assert decision.route == "workflow"
    assert decision.workflow == "writing_check"
    assert decision.tool_hint == [
        "detect_duplicate",
        "suggest_title",
        "suggest_tags",
    ]


def test_auto_routes_to_agent():
    decision = RequestRouter().route({"intent": "auto", "question": "q"})

    assert decision.route == "agent"
    assert decision.workflow is None


def test_writing_check_without_draft_is_rejected():
    with pytest.raises(ValueError):
        RequestRouter().route({"intent": "writing_check"})


def test_writing_check_with_empty_draft_is_rejected():
    with pytest.raises(ValueError):
        RequestRouter().route(
            {
                "intent": "writing_check",
                "draft": {"title": "", "body": ""},
            }
        )


def test_writing_check_rejects_non_string_draft():
    with pytest.raises(ValueError):
        RequestRouter().route(
            {
                "intent": "writing_check",
                "draft": {"title": 1, "body": "b"},
            }
        )


def test_intent_must_be_a_string():
    with pytest.raises(ValueError):
        RequestRouter().route({"intent": 1, "question": "q"})


def test_post_summary_routes_to_workflow():
    decision = RequestRouter().route(
        {"intent": "post_summary", "question": "RAG 글 요약해줘"}
    )

    assert decision.route == "workflow"
    assert decision.workflow == "post_summary"
    assert decision.tool_hint == ["search_posts", "summarize_thread"]


def test_post_summary_requires_question():
    with pytest.raises(ValueError):
        RequestRouter().route({"intent": "post_summary"})

    with pytest.raises(ValueError):
        RequestRouter().route({"intent": "post_summary", "question": "  "})


def test_post_summary_rejects_non_string_post_id():
    with pytest.raises(ValueError):
        RequestRouter().route(
            {"intent": "post_summary", "question": "q", "post_id": 1}
        )
