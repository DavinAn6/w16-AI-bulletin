"""Native function calling → Agent Selection."""

import json

import llm
from agent.types import Selection, ToolCall


class LlmToolSelector:
    def __init__(self, chat_tools=None):
        self.chat_tools = chat_tools or llm.chat_tools

    def select(self, messages, tools, model=None):
        message = self.chat_tools(
            messages,
            tools,
            model=model,
            allow_tools=True,
        )
        return self._selection(message)

    def finalize(self, messages, model=None):
        message = self.chat_tools(
            messages,
            [],
            model=model,
            allow_tools=False,
        )
        return Selection(
            final=message.get("content") or "",
            assistant_message=message,
        )

    def _selection(self, message):
        tool_calls = []
        for raw in message.get("tool_calls") or []:
            function = raw.get("function") or {}
            name = function.get("name")
            if not name:
                continue
            raw_arguments = function.get("arguments") or "{}"
            try:
                arguments = json.loads(raw_arguments)
            except (json.JSONDecodeError, TypeError):
                arguments = {}
            if not isinstance(arguments, dict):
                arguments = {}
            tool_calls.append(
                ToolCall(
                    name=name,
                    arguments=arguments,
                    id=raw.get("id"),
                )
            )

        final = None if tool_calls else (message.get("content") or "")
        return Selection(
            tool_calls=tool_calls,
            final=final,
            assistant_message=message,
        )
