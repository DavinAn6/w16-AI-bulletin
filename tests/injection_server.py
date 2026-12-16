"""프롬프트 인젝션 평가 전용 메모리 DB·실제 AI MCP 서버."""
import asyncio
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.evaluate_injection import server

if __name__ == '__main__':
    asyncio.run(server())
