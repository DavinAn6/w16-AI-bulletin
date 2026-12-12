"""HTTP·CLI·MCP에서 각자의 응답으로 변환할 애플리케이션 예외."""


class ValidationError(Exception):
    """공용 기능의 입력이 유효하지 않다."""


class PostNotFoundError(Exception):
    """요청한 게시글이 존재하지 않는다."""
