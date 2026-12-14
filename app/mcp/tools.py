"""MCP 도구 호출 순서와 게시판 서비스 연결."""
import time

from app import board_service, board_tools, posts
from app.mcp.call_log import log_call
from app.mcp.errors import error_response
from app.mcp.validation import validate, validate_output


class ToolService:
    def __init__(self, database_provider, ai_provider):
        self.database_provider = database_provider
        self.ai_provider = ai_provider

    def call(self, name, arguments):
        started = time.perf_counter()
        validated = None
        try:
            validated = validate(name, arguments)
            data = self._execute(name, validated)
            validate_output(name, data)
            result = {'ok': True, 'data': data}
        except Exception as error:
            result = error_response(error)
        log_call(name, validated, result, time.perf_counter() - started)
        return result

    def _execute(self, name, validated):
        db = self.database_provider()
        if name == 'search_posts':
            return board_tools.search_posts(db, **validated)
        if name == 'get_post':
            return posts.get_post(db, **validated)
        if name == 'suggest_tags':
            return board_tools.suggest_tags(db, ai_provider=self.ai_provider, **validated)
        return board_service.summarize_thread(db, validated['post_id'], self.ai_provider)
