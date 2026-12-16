"""요청별 메모리 상태와 단일 MCP 세션을 사용하는 LangGraph 실행기."""
import asyncio
from datetime import datetime, timezone
from uuid import uuid4

from langgraph.graph import StateGraph, START, END
from langgraph.runtime import Runtime

from app.agent import policy
from app.agent.state import AgentState, ToolStep, initial_state
from app.agent.tools import Toolbox, StopRun, MAX_TOOLS, MAX_DETAILS, blocking
from app.llm import AIError
from app.mcp import client

TIMEOUT = 60
MAX_LLM = 4


async def required(state: AgentState, runtime: Runtime[Toolbox]):
    tools, request = runtime.context, state['request']
    kind = state['kind']
    if kind == 'board_question':
        answer = await tools.call(state, 'rag_answer', question=request['message'])
        return {'steps': state['steps'], 'seen': state['seen'], 'final': answer}
    if kind == 'comment_summary':
        data = await tools.call(state, 'summarize_thread', post_id=request['post_id'])
        note = '\n긴 글의 앞부분만 요약했어요.' if data['truncated'] else ''
        return {'steps': state['steps'], 'seen': state['seen'], 'final': {'answer': data['summary'] + note}}
    title, body = request['title'], request['body']
    tag_args = dict(title=title, body=body, existing_tags=request['tags'])
    if kind == 'duplicate_check':
        chunks = await tools.call(state, 'rag_search', question=(title + '\n' + body)[:1000])
        tag_args['candidates'] = [{'post_id': c['post_id'], 'score': c['score']} for c in chunks]
        if state['candidates']:
            await tools.call(state, 'get_post', post_id=next(iter(state['candidates'])))
    await tools.call(state, 'suggest_tags', **tag_args)
    return tool_updates(state)


def tool_updates(state: AgentState):
    return dict(steps=state['steps'], seen=state['seen'], candidates=state['candidates'],
                details=state['details'], tags=state['tags'])


async def decide(state: AgentState, runtime: Runtime[Toolbox]):
    tools = runtime.context
    actions = ['finish']
    if state['remaining'] > 1 and len(state['steps']) < MAX_TOOLS:
        actions.extend(['search_posts', 'rag_search'])
        if len(state['details']) < MAX_DETAILS and state['candidates'].keys() - {p['id'] for p in state['details']}:
            actions.append('get_post')
    context = dict(request=state['request'], kind=state['kind'], candidates=state['candidates'],
                   details=state['details'], tags=state['tags'], history=state['steps'])
    decision = await blocking(policy.decide, tools.ai, context, actions)
    action = decision['action']
    if action not in actions:
        raise StopRun('limit', '허용된 작업 범위 또는 실행 한도를 벗어나 중단했어요.')
    update = dict(remaining=state['remaining'] - 1, decision=decision)
    if action != 'finish':
        return update
    refs = {p['id']: p['title'] for p in state['details']}
    refs.update(state['candidates'])
    suggestion = {'title': decision['title'].strip()[:200], 'tags': state['tags']}
    if state['kind'] == 'duplicate_check':
        suggestion.update(duplicate=decision['duplicate'] if state['details'] else 'unknown',
                          action=decision['recommendation'] if state['details'] else 'create_post')
    answer = decision['answer'].strip()
    if not answer or not suggestion['title']:
        raise StopRun('invalid_output', '점검 결과를 완성하지 못했어요.')
    if state['kind'] == 'duplicate_check' and not state['details']:
        answer = '비교할 유사 게시글을 찾지 못해 중복 여부를 판단하기 어려워요.'
    return dict(update, final=dict(answer=answer, suggestion=suggestion,
                                 references=[dict(post_id=k, title=v) for k, v in list(refs.items())[:3]]))


async def extra(state: AgentState, runtime: Runtime[Toolbox]):
    decision = state['decision']
    name, value = decision['action'], decision['argument'].strip()
    if not value or len(value) > (200 if name == 'search_posts' else 1000):
        raise StopRun('invalid_input', '추가 검색 인자가 올바르지 않아요.')
    if name == 'get_post':
        await runtime.context.call(state, name, post_id=value.lower())
    elif name == 'search_posts':
        await runtime.context.call(state, name, keyword=value, limit=3)
    else:
        await runtime.context.call(state, name, question=value)
    return tool_updates(state)


def build_graph():
    graph = StateGraph(AgentState, context_schema=Toolbox)
    graph.add_node('required', required)
    graph.add_node('decide', decide)
    graph.add_node('extra', extra)
    graph.add_edge(START, 'required')
    graph.add_conditional_edges('required', lambda s: END if 'final' in s else 'decide')
    graph.add_conditional_edges('decide', lambda s: END if 'final' in s else 'extra')
    graph.add_edge('extra', 'decide')
    return graph.compile()


GRAPH = build_graph()


async def execute(request, tools, result, steps):
    remaining = MAX_LLM
    if request['review']:
        kind, draft = 'duplicate_check', ''
    else:
        intent = await blocking(policy.classify, tools.ai, request)
        remaining -= 1
        kind, draft = intent['request_type'], intent['draft'].strip()
        if kind not in policy.TYPES:
            raise StopRun('invalid_input', '요청 유형을 확인해 주세요.')
    result['request_type'] = kind
    if kind == 'comment_summary' and not request['post_id']:
        raise StopRun('needs_input', '요약할 게시글의 ID를 입력해 주세요.')
    if kind in ('writing_help', 'duplicate_check'):
        if not request.get('body') and draft and draft in request['message']:
            request['body'] = draft
        if not request.get('body'):
            raise StopRun('needs_input', '점검할 질문 초안이나 주제를 입력해 주세요.')
        request.setdefault('title', request['body'][:80].strip())
    state = initial_state(request, kind, remaining, steps)
    if kind == 'board_question':
        return await GRAPH.ainvoke(state, context=tools)
    async with client.connect() as session:
        tools.session = session
        return await GRAPH.ainvoke(state, context=tools)


async def run(db, ai, data):
    request = policy.parse(data)
    tools = Toolbox(db, ai)
    steps: list[ToolStep] = []
    result = dict(run_id=uuid4().hex, request_type=None, references=[], errors=[],
                  suggestion=None, insufficient_evidence=False)
    reason = 'completed'
    try:
        async with asyncio.timeout(TIMEOUT):
            state = await execute(request, tools, result, steps)
            result.update(state['final'])
    except Exception as error:
        # MCP 세션 종료 시 AnyIO가 실행 예외를 그룹으로 감쌀 수 있다.
        while isinstance(error, ExceptionGroup):
            error = error.exceptions[0]
        if isinstance(error, StopRun):
            reason, message = error.reason, str(error)
        elif isinstance(error, TimeoutError):
            reason, message = 'timeout', '60초 안에 작업을 마치지 못했어요.'
        elif isinstance(error, AIError):
            reason, message = 'ai_error', str(error)
        else:
            reason, message = 'execution_error', 'Agent 실행에 실패했어요. 서버 연결을 확인해 주세요.'
        result.update(answer=message, errors=[] if reason == 'needs_input' else [message])
    result.update(termination_reason=reason, used_tools=[step['tool'] for step in steps])
    db.ai_runs.insert_one(dict(run_id=result['run_id'], request_type=result['request_type'],
                               steps=steps, termination_reason=reason, errors=result['errors'],
                               created_at=datetime.now(timezone.utc)))
    return result
