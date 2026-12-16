"""Agent가 선택할 수 있는 작업과 실제 호출 직전의 제한 검사."""
import json

from app.agent.state import AgentState

MAX_TOOLS = 5
MAX_DETAILS = 2
SEARCH_ACTIONS = ('search_posts', 'rag_search')
ALLOWED_TOOLS = frozenset((*SEARCH_ACTIONS, 'get_post', 'rag_answer', 'summarize_thread', 'suggest_tags'))


class StopRun(Exception):
    def __init__(self, reason, message):
        self.reason = reason
        super().__init__(message)


def has_capacity(state: AgentState, name: str) -> bool:
    if len(state['steps']) >= MAX_TOOLS:
        return False
    return name != 'get_post' or len(state['details']) < MAX_DETAILS


def available_actions(state: AgentState) -> list[str]:
    # 마지막 모델 호출은 최종 응답을 위해 남겨 둔다.
    actions = ['finish']
    if state['remaining'] > 1:
        actions.extend(name for name in SEARCH_ACTIONS if has_capacity(state, name))
        unseen = state['candidates'].keys() - {post['id'] for post in state['details']}
        if unseen and has_capacity(state, 'get_post'):
            actions.append('get_post')
    return actions


def reserve_call(state: AgentState, name: str, args: dict) -> None:
    if name not in ALLOWED_TOOLS:
        raise StopRun('forbidden', '허용되지 않은 도구 요청을 중단했어요.')
    if name == 'get_post' and args.get('post_id') not in state['candidates']:
        raise StopRun('forbidden', '검색 결과에 없는 게시글은 조회할 수 없어요.')
    key = (name, ' '.join(json.dumps(args, ensure_ascii=False, sort_keys=True).casefold().split()))
    if key in state['seen']:
        raise StopRun('repeat', '같은 도구 요청이 반복돼 중단했어요.')
    if not has_capacity(state, name):
        raise StopRun('limit', '도구 호출 한도에 도달했어요.')
    state['seen'].add(key)
