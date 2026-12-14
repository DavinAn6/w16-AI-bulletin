"""Agent loop shared types."""

from dataclasses import dataclass, field


DEFAULT_STEP_POLICY = {
    "deterministic": None,
    "tool_args": "default",
    "planning": "default",
    "final": "default",
}


@dataclass(frozen=True)
class RouteDecision:
    route: str = "agent"
    workflow: str | None = None
    initial_model: str | None = "default"
    step_policy: dict[str, str | None] = field(
        default_factory=lambda: dict(DEFAULT_STEP_POLICY)
    )
    tool_hint: list[str] = field(default_factory=list)
    max_steps: int = 5
    reason: str = ""


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict
    id: str | None = None


@dataclass
class Selection:
    tool_calls: list[ToolCall] = field(default_factory=list)
    final: str | None = None
    assistant_message: dict | None = None
