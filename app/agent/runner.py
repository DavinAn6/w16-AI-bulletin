"""요청별 메모리 상태와 단일 MCP 세션을 사용하는 LangGraph 실행기."""
import asyncio

from langgraph.graph import StateGraph, START, END
from langgraph.runtime import Runtime

from app.agent import policy, response, run_log
from app.agent.guards import StopRun, available_actions
from app.agent.state import AgentState, ToolStep, initial_state
from app.agent.tools import Toolbox, blocking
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
        return {'steps': state['steps'], 'seen': state['seen'], 'final': response.summary(data)}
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
    actions = available_actions(state)
    context = dict(request=state['request'], kind=state['kind'], candidates=state['candidates'],
                   details=state['details'], tags=state['tags'], history=state['steps'])
    decision = await blocking(policy.decide, tools.ai, context, actions)
    action = decision['action']
    if action not in actions:
        raise StopRun('limit', '허용된 작업 범위 또는 실행 한도를 벗어나 중단했어요.')
    update = dict(remaining=state['remaining'] - 1, decision=decision)
    if action == 'finish':
        update['final'] = response.suggestion_result(state, decision)
    return update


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


async def classify(request, ai):
    if request['review']:
        return 'duplicate_check', '', MAX_LLM
    intent = await blocking(policy.classify, ai, request)
    if intent['request_type'] not in policy.TYPES:
        raise StopRun('invalid_input', '요청 유형을 확인해 주세요.')
    return intent['request_type'], intent['draft'].strip(), MAX_LLM - 1


def prepare_request(request, kind, draft):
    if kind == 'comment_summary' and not request['post_id']:
        raise StopRun('needs_input', '요약할 게시글의 ID를 입력해 주세요.')
    if kind in ('writing_help', 'duplicate_check'):
        if not request.get('body') and draft and draft in request['message']:
            request['body'] = draft
        if not request.get('body'):
            raise StopRun('needs_input', '점검할 질문 초안이나 주제를 입력해 주세요.')
        request.setdefault('title', request['body'][:80].strip())


async def execute(state: AgentState, tools: Toolbox):
    if state['kind'] == 'board_question':
        return await GRAPH.ainvoke(state, context=tools)
    async with client.connect() as session:
        tools.session = session
        return await GRAPH.ainvoke(state, context=tools)


async def run(db, ai, data):
    request = policy.parse(data)
    tools = Toolbox(db, ai)
    steps: list[ToolStep] = []
    kind = None
    try:
        async with asyncio.timeout(TIMEOUT):
            kind, draft, remaining = await classify(request, ai)
            prepare_request(request, kind, draft)
            state = await execute(initial_state(request, kind, remaining, steps), tools)
            outcome = state['final']
    except Exception as error:
        outcome = response.failure(error, TIMEOUT)

    result = response.build(kind, steps, outcome)
    run_log.save(db, result, steps)
    return result
