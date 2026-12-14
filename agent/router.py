"""Request routing.

현재 구현은 default model/agent route만 반환한다.
나중에 intent/workflow/model router를 이 경계에 추가한다.
"""

from agent.types import RouteDecision


class DefaultRouter:
    def route(self, request):
        return RouteDecision(reason="default")
