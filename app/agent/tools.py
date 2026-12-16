import asyncio
import time
from dataclasses import dataclass
from typing import Any

from anyio.to_thread import run_sync

from app import rag, retrieval
from app.agent.guards import StopRun, reserve_call
from app.agent.state import AgentState, ToolStep
from app.llm import AIError


async def blocking(function, *args):
    # 요청이 취소되면 동기 SDK의 응답을 기다리지 않는다.
    return await run_sync(function, *args, abandon_on_cancel=True)


@dataclass
class Toolbox:
    """실행 컨텍스트에만 존재하는 외부 의존성."""
    db: Any
    ai: Any
    session: Any = None

    async def call(self, state: AgentState, name, **args):
        reserve_call(state, name, args)
        started = time.monotonic()
        step = ToolStep(tool=name, arguments=args, success=False)
        state['steps'].append(step)
        try:
            data = await self._execute(name, args)
            record_result(state, step, data)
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

    async def _execute(self, name, args):
        if name == 'rag_answer':
            return await blocking(rag.ask, self.db, args['question'], self.ai)
        if name == 'rag_search':
            chunks = await blocking(retrieval.search_chunks, self.db, args['question'], self.ai)
            return [c for c in chunks if c['score'] >= retrieval.MIN_SCORE]

        response = await self.session.call_tool(name, args)
        payload = response.structuredContent or {}
        if response.isError or not payload.get('ok'):
            error = payload.get('error', {})
            raise StopRun('tool_error', error.get('message', '게시판 도구 실행에 실패했어요.'))
        return payload['data']


def record_result(state: AgentState, step: ToolStep, data):
    name = step['tool']
    if name == 'rag_answer':
        step['result'] = [r['post_id'] for r in data['references']]
    elif name == 'rag_search':
        for chunk in data:
            state['candidates'].setdefault(chunk['post_id'], chunk['title'])
        step['result'] = [c['post_id'] for c in data]
    elif name == 'search_posts':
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
    elif name == 'summarize_thread':
        step['result'] = {'cached': data['cached'], 'truncated': data['truncated']}
