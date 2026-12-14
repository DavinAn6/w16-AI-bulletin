"""MCP 도구 호출 순서와 게시판 서비스 연결."""
import time
from collections.abc import Callable
from dataclasses import dataclass

from app import board_service, board_tools, posts
from app.errors import ValidationError
from app.mcp import validation
from app.mcp.call_log import log_call
from app.mcp.errors import error_response


@dataclass(frozen=True)
class ToolSpec:
    normalize: Callable[..., dict]
    handler: Callable[..., dict]
    needs_ai: bool = False
    read_only: bool = True


TOOLS = {
    'search_posts': ToolSpec(board_tools.validate_search, board_tools.search_posts),
    'get_post': ToolSpec(validation.post_id_args, posts.get_post),
    'suggest_tags': ToolSpec(validation.tag_args, board_tools.suggest_tags, needs_ai=True),
    'summarize_thread': ToolSpec(validation.post_id_args, board_service.summarize_thread,
                                 needs_ai=True, read_only=False),
}


class ToolService:
    def __init__(self, database_provider, ai_provider):
        self.database_provider = database_provider
        self.ai_provider = ai_provider

    def call(self, name, arguments):
        started = time.perf_counter()
        validated = None
        tool = TOOLS.get(name)
        try:
            if tool is None:
                raise ValidationError('등록되지 않은 도구입니다.')
            validation.validate_input(name, arguments)
            validated = tool.normalize(**arguments)
            dependencies = {'ai_provider': self.ai_provider} if tool.needs_ai else {}
            data = tool.handler(self.database_provider(), **validated, **dependencies)
            validation.validate_output(name, data)
            result = {'ok': True, 'data': data}
        except Exception as error:
            result = error_response(error)
        log_call(name if tool else 'unknown', validated, result, time.perf_counter() - started)
        return result
