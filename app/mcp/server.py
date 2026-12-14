"""로컬 stdio MCP 서버. stdout은 프로토콜 전용, 로그는 stderr로 보낸다."""
import asyncio
import json
import logging

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, CallToolResult, TextContent, ToolAnnotations

from app.db import connect_database
from app.llm import AIService
from app.mcp.schemas import DESCRIPTIONS, INPUTS, output_schema
from app.mcp.tools import ToolService


def create_server(service):
    server = Server('living-qa')

    @server.list_tools()
    async def list_tools():
        return [Tool(name=name, description=DESCRIPTIONS[name], inputSchema=definition,
                     outputSchema=output_schema(name),
                     annotations=ToolAnnotations(readOnlyHint=name != 'summarize_thread',
                                                 destructiveHint=False))
                for name, definition in INPUTS.items()]

    @server.call_tool(validate_input=False)
    async def call_tool(name, arguments):
        result = await asyncio.to_thread(service.call, name, arguments)
        return CallToolResult(content=[TextContent(type='text', text=json.dumps(result, ensure_ascii=False))],
                              structuredContent=result, isError=not result['ok'])

    return server


async def run(service):
    server = create_server(service)
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


def main():
    logging.basicConfig(level=logging.INFO)
    client = db = ai = None

    def database():
        nonlocal client, db
        if db is None:
            client, db = connect_database()
        return db

    def provider():
        nonlocal ai
        if ai is None:
            ai = AIService()
        return ai

    try:
        asyncio.run(run(ToolService(database, provider)))
    finally:
        if client is not None:
            client.close()


if __name__ == '__main__':
    main()
