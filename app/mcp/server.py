"""로컬 stdio MCP 서버. stdout은 프로토콜 전용, 로그는 stderr로 보낸다."""
import asyncio
import json
import logging

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, CallToolResult, TextContent, ToolAnnotations

from app.services import Services
from app.mcp.schemas import DESCRIPTIONS, INPUTS, output_schema
from app.mcp.tools import TOOLS, ToolService


def create_server(service):
    server = Server('living-qa')

    @server.list_tools()
    async def list_tools():
        return [Tool(name=name, description=DESCRIPTIONS[name], inputSchema=INPUTS[name],
                     outputSchema=output_schema(name),
                     annotations=ToolAnnotations(readOnlyHint=tool.read_only,
                                                 destructiveHint=False))
                for name, tool in TOOLS.items()]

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
    services = Services()
    try:
        asyncio.run(run(ToolService(services.database, services.ai)))
    finally:
        services.close()


if __name__ == '__main__':
    main()
