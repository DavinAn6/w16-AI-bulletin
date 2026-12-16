"""요청마다 새로 구성하는 LangGraph 실행 데이터."""
from typing import NotRequired, TypedDict


class ToolStep(TypedDict):
    tool: str
    arguments: dict
    success: bool
    result: NotRequired[list[str] | str | dict]
    error: NotRequired[str]
    duration_ms: NotRequired[int]


class AgentState(TypedDict):
    request: dict
    kind: str
    remaining: int
    steps: list[ToolStep]
    seen: set[tuple[str, str]]
    candidates: dict[str, str]
    details: list[dict]
    tags: list[str]
    decision: NotRequired[dict]
    final: NotRequired[dict]


def initial_state(request: dict, kind: str, remaining: int, steps: list[ToolStep]) -> AgentState:
    # 실행 도중 예외가 발생해도 호출 측에서 마지막 단계까지 기록할 수 있도록 공유한다.
    return AgentState(request=request, kind=kind, remaining=remaining, steps=steps,
                      seen=set(), candidates={}, details=[], tags=[])
