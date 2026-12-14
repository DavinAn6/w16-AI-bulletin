"""Request routing.

intent/draft 같은 구조 신호만 보고 workflow/agent를 고른다.
텍스트 키워드 분류는 하지 않는다.
"""

from agent.types import RouteDecision

WRITING_TOOLS = ["detect_duplicate", "suggest_title", "suggest_tags"]
POST_SUMMARY_TOOLS = ["search_posts", "summarize_thread"]


class RequestRouter:
    def route(self, request):
        intent = request.get("intent") or "auto"
        if not isinstance(intent, str):
            raise ValueError("intent must be a string")
        intent = intent.lower()

        if intent == "post_summary":
            question = request.get("question")
            if not isinstance(question, str) or not question.strip():
                raise ValueError("question is required")
            post_id = request.get("post_id")
            if post_id is not None and not isinstance(post_id, str):
                raise ValueError("post_id must be a string")
            return RouteDecision(
                route="workflow",
                workflow="post_summary",
                initial_model="default",
                tool_hint=list(POST_SUMMARY_TOOLS),
                max_steps=2,
                reason="intent=post_summary",
            )

        if intent == "writing_check":
            draft = request.get("draft")
            if not isinstance(draft, dict):
                raise ValueError("draft is required")
            title = draft.get("title")
            body = draft.get("body")
            if not isinstance(title, str) or not isinstance(body, str):
                raise ValueError("draft title and body must be strings")
            title = title.strip()
            body = body.strip()
            if not title or not body:
                raise ValueError("draft title and body are required")
            return RouteDecision(
                route="workflow",
                workflow="writing_check",
                initial_model="default",
                tool_hint=list(WRITING_TOOLS),
                # ADR-0032 route 표의 writing_check 상한.
                # workflow는 LLM loop를 타지 않으므로 실제 steps=3은 tool 단계 수다.
                max_steps=3,
                reason="intent=writing_check",
            )

        return RouteDecision(reason="auto/default")


class DefaultRouter:
    def route(self, request):
        return RouteDecision(reason="default")
