import asyncio
import json
import time
from dataclasses import dataclass
from typing import Any

from anyio.to_thread import run_sync

from app import rag, retrieval
from app.agent.state import AgentState, ToolStep
from app.llm import AIError

MAX_TOOLS = 5
MAX_DETAILS = 2


async def blocking(function, *args):
    # 요청이 취소되면 동기 SDK의 응답을 기다리지 않는다.
    return await run_sync(function, *args, abandon_on_cancel=True)


class StopRun(Exception):
    def __init__(self, reason, message):
        self.reason = reason
        super().__init__(message)


@dataclass
class Toolbox:
    """실행 컨텍스트에만 존재하는 외부 의존성."""
    db: Any
    ai: Any
    session: Any = None

    async def call(self, state: AgentState, name, **args):
        if name not in ('rag_search', 'rag_answer', 'get_post', 'search_posts', 'summarize_thread', 'suggest_tags'):
            raise StopRun('forbidden', '허용되지 않은 도구 요청을 중단했어요.')
        if name == 'get_post' and args.get('post_id') not in state['candidates']:
            raise StopRun('forbidden', '검색 결과에 없는 게시글은 조회할 수 없어요.')
        key = (name, ' '.join(json.dumps(args, ensure_ascii=False, sort_keys=True).casefold().split()))
        if key in state['seen']:
            raise StopRun('repeat', '같은 도구 요청이 반복돼 중단했어요.')
        if len(state['steps']) >= MAX_TOOLS or (name == 'get_post' and len(state['details']) >= MAX_DETAILS):
            raise StopRun('limit', '도구 호출 한도에 도달했어요.')
        state['seen'].add(key)
        started = time.monotonic()
        step = ToolStep(tool=name, arguments=args, success=False)
        state['steps'].append(step)
        try:
            if name == 'rag_answer':
                data = await blocking(rag.ask, self.db, args['question'], self.ai)
                step['result'] = [r['post_id'] for r in data['references']]
            elif name == 'rag_search':
                chunks = await blocking(retrieval.search_chunks, self.db, args['question'], self.ai)
                data = [c for c in chunks if c['score'] >= retrieval.MIN_SCORE]
                for chunk in data:
                    state['candidates'].setdefault(chunk['post_id'], chunk['title'])
                step['result'] = [c['post_id'] for c in data]
            else:
                response = await self.session.call_tool(name, args)
                payload = response.structuredContent or {}
                if response.isError or not payload.get('ok'):
                    error = payload.get('error', {})
                    raise StopRun('tool_error', error.get('message', '게시판 도구 실행에 실패했어요.'))
                data = payload['data']
                if name == 'search_posts':
                    step['result'] = [p['id'] for p in data['posts']]
                    for post in data['posts']:
                        state['candidates'].setdefault(post['id'], post['title'])
                elif name == 'get_post':
                    state['details'].append(dict(id=data['id'], title=data['title'], body=data['body'][:2500],
                                             comments=[c['body'][:300] for c in data['comments'][:3]]))
                    step['result'] = data['id']
                elif name == 'suggest_tags':
                    state['tags'] = data['tags'][:5]
                    step['result'] = state['tags']
                else:
                    step['result'] = {'cached': data['cached'], 'truncated': data['truncated']}
            step['success'] = True
            return data
        except (AIError, StopRun) as error:
            step['error'] = str(error)
            raise
        except asyncio.CancelledError:
            step['error'] = '실행 시간 초과'
            raise
        except Exception as error:
            step['error'] = '검색 또는 게시판 도구 연결에 실패했어요.'
            raise StopRun('tool_error', step['error']) from error
        finally:
            step['duration_ms'] = round((time.monotonic() - started) * 1000)
