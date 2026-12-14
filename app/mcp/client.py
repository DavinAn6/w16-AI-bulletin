"""공식 MCP 클라이언트의 stdio 세션. 같은 세션에서 여러 도구를 호출한다."""
import sys
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[2]


@asynccontextmanager
async def connect(server_path=None):
    parameters = StdioServerParameters(command=sys.executable,
                                       args=[str(server_path)] if server_path else ['-m', 'app.mcp.server'], cwd=str(ROOT))
    async with stdio_client(parameters) as (read, write):
        async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=90)) as session:
            await session.initialize()
            yield session
