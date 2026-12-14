"""실제 stdio MCP 요청·응답 확인. --offline은 테스트 전용 DB·AI를 사용한다."""
import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from jsonschema import validate
from app.mcp.client import connect


async def check(offline=False):
    async with connect(ROOT / 'tests/mcp_fixture_server.py' if offline else None) as session:
        tools = (await session.list_tools()).tools
        definitions = {tool.name: tool for tool in tools}
        assert set(definitions) == {'search_posts', 'get_post', 'suggest_tags', 'summarize_thread'}
        print(json.dumps({'tools': list(definitions), 'offline': offline}))

        async def call(name, arguments, error=None):
            result = await session.call_tool(name, arguments)
            payload = result.structuredContent
            validate(payload, definitions[name].outputSchema)
            assert result.isError == bool(error), (name, payload)
            assert payload['ok'] == (error is None)
            if error:
                assert payload['error']['code'] == error, payload
            print(json.dumps({'tool': name, 'arguments': arguments, 'response': payload}, ensure_ascii=True))
            return payload.get('data')

        found = await call('search_posts', {'limit': 1})
        assert found['posts'], 'seed 데이터가 필요합니다.'
        post = found['posts'][0]
        await call('get_post', {'post_id': post['id']})
        await call('suggest_tags', {'title': post['title'], 'body': post['body']})
        await call('summarize_thread', {'post_id': post['id']})
        cached = await call('summarize_thread', {'post_id': post['id']})
        assert cached['cached'] is True
        for name, args in [('search_posts', {'limit': 0}), ('get_post', {'post_id': 'bad'}),
                           ('suggest_tags', {'title': ' ', 'body': 'test'}),
                           ('summarize_thread', {'post_id': 'bad'})]:
            await call(name, args, 'invalid_input')
        await call('search_posts', {'date_from': '2026-12-10', 'date_to': '2026-12-01'}, 'invalid_input')
        await call('get_post', {'post_id': '000000000000000000000000'}, 'not_found')
        print('MCP checks passed: 4 tools, schemas, cache, invalid inputs, missing post.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--offline', action='store_true', help='실제 DB·AI 대신 테스트 전용 서버 사용')
    args = parser.parse_args()
    try:
        asyncio.run(check(args.offline))
    except Exception as error:
        print(f'MCP check failed: {type(error).__name__}. Check server configuration.', file=sys.stderr)
        sys.exit(1)
