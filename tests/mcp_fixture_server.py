"""외부 연결 없이 실제 stdio 프로토콜을 검증하는 테스트 전용 서버."""
import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import mongomock
from app import retrieval
from app.mcp.tools import ToolService
from app.mcp.server import run
from scripts.seed import seed_posts


class FakeAI:
    model = 'fixture'

    def generate_text(self, instructions, text, *, max_output_tokens):
        return '테스트용 게시글·댓글 요약'


def main():
    logging.basicConfig(level=logging.INFO)
    db = mongomock.MongoClient(tz_aware=True).fixture
    seed_posts(db)
    # Atlas 검색은 대체하되 MCP 서버·클라이언트·서비스·캐시는 그대로 실행한다.
    retrieval.search_chunks = lambda *args: [{'post_id': '5eed00000000000000000001', 'score': 0.9}]
    asyncio.run(run(ToolService(lambda: db, FakeAI)))


if __name__ == '__main__':
    main()
