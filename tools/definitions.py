"""Tool 정의(스키마 + handler 연결).

도구가 늘어나면 이 파일을 search/writing/report 모듈로 나눌 수 있게
그룹 dict로 유지한다. registry는 TOOLS만 가져다 쓴다.
"""

from tools import handlers

SEARCH_TOOLS = {
    "search_posts": {
        "description": "게시판 글 목록을 찾는다. 의미 검색(query) 또는 태그·기간·키워드 조건 조회. '이번 주 RAG 관련 글'처럼 주제와 기간이 함께 있으면 tag/query와 days를 함께 넣는다. query가 없으면 tag/days/keyword 중 최소 하나가 필요하다. 중복 판정에는 쓰지 않는다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1, "maxLength": 200},
                "keyword": {"type": "string", "minLength": 1, "maxLength": 100},
                "tag": {"type": "string", "minLength": 1, "maxLength": 30},
                "days": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 365,
                },
                "include_ai_tags": {"type": "boolean", "default": False},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 10,
                    "default": 5,
                },
            },
            "additionalProperties": False,
        },
        "handler": handlers.search_posts,
    },
    "get_post": {
        "description": "글 ID로 본문과 댓글을 가져온다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "post_id": {"type": "string", "minLength": 1, "maxLength": 64},
            },
            "required": ["post_id"],
            "additionalProperties": False,
        },
        "handler": handlers.get_post,
    },
    "detect_duplicate": {
        "description": "새 글을 올리기 전에 비슷한 기존 글을 찾아 중복 의심 여부를 반환한다. 일반 검색에는 쓰지 않는다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "minLength": 1, "maxLength": 200},
                "body": {"type": "string", "maxLength": 5000, "default": ""},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 10,
                    "default": 3,
                },
            },
            "required": ["title"],
            "additionalProperties": False,
        },
        "handler": handlers.detect_duplicate,
    },
}

WRITING_TOOLS = {
    "compose_draft": {
        "description": "게시판의 관련 글을 참고해 새 글 초안(title/body/tags)을 만든다. 저장·발행하지 않는다. topic은 주제, title/body는 기존 입력 힌트다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "minLength": 1, "maxLength": 200},
                "title": {"type": "string", "maxLength": 200, "default": ""},
                "body": {"type": "string", "maxLength": 5000, "default": ""},
            },
            "required": ["topic"],
            "additionalProperties": False,
        },
        "handler": handlers.compose_draft,
    },
    "suggest_title": {
        "description": "글 본문으로 제목 후보를 제안한다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "body": {"type": "string", "minLength": 1, "maxLength": 5000},
                "title": {"type": "string", "maxLength": 200, "default": ""},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 5,
                    "default": 3,
                },
            },
            "required": ["body"],
            "additionalProperties": False,
        },
        "handler": handlers.suggest_title,
    },
    "suggest_tags": {
        "description": "새 글 제목·본문으로 태그 후보를 제안한다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "minLength": 1, "maxLength": 200},
                "body": {"type": "string", "maxLength": 5000, "default": ""},
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 5,
                    "default": 5,
                },
            },
            "required": ["title"],
            "additionalProperties": False,
        },
        "handler": handlers.suggest_tags,
    },
    "summarize_thread": {
        "description": "특정 글 ID의 본문·댓글·전체를 요약한다. 제목만 알고 post_id를 모르면 먼저 search_posts로 후보를 찾는다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "post_id": {"type": "string", "minLength": 1, "maxLength": 64},
                "scope": {
                    "type": "string",
                    "enum": ["post", "comments", "all"],
                    "default": "all",
                },
            },
            "required": ["post_id"],
            "additionalProperties": False,
        },
        "handler": handlers.summarize_thread,
    },
}

REPORT_TOOLS = {
    "weekly_report": {
        "description": "게시판 전체 활동량(글·댓글 수, 상위 태그) 통계를 집계한다. 특정 주제나 태그의 글 목록 검색에는 쓰지 않는다.",
        "input_schema": {
            "type": "object",
            "properties": {
                "days": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 90,
                    "default": 7,
                },
            },
            "additionalProperties": False,
        },
        "handler": handlers.weekly_report,
    },
}


TOOLS = {**SEARCH_TOOLS, **WRITING_TOOLS, **REPORT_TOOLS}
