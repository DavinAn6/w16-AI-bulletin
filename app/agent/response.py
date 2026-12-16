"""도구 결과와 실행 종료 사유를 웹 API 응답으로 변환한다."""
from uuid import uuid4

from app.agent.guards import StopRun
from app.agent.state import AgentState, ToolStep
from app.llm import AIError


def summary(data):
    note = '\n긴 글의 앞부분만 요약했어요.' if data['truncated'] else ''
    return {'answer': data['summary'] + note}


def suggestion_result(state: AgentState, decision: dict):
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
    return dict(answer=answer, suggestion=suggestion,
                references=[dict(post_id=k, title=v) for k, v in list(refs.items())[:3]])


def failure(error: Exception, timeout: int):
    # MCP 세션 종료 시 AnyIO가 실행 예외를 그룹으로 감쌀 수 있다.
    while isinstance(error, ExceptionGroup):
        error = error.exceptions[0]
    if isinstance(error, StopRun):
        reason, message = error.reason, str(error)
    elif isinstance(error, TimeoutError):
        reason, message = 'timeout', f'{timeout}초 안에 작업을 마치지 못했어요.'
    elif isinstance(error, AIError):
        reason, message = 'ai_error', str(error)
    else:
        reason, message = 'execution_error', 'Agent 실행에 실패했어요. 서버 연결을 확인해 주세요.'
    return dict(termination_reason=reason, answer=message,
                errors=[] if reason == 'needs_input' else [message])


def build(kind: str | None, steps: list[ToolStep], outcome: dict):
    result = dict(run_id=uuid4().hex, request_type=kind, references=[], errors=[],
                  suggestion=None, insufficient_evidence=False, termination_reason='completed')
    result.update(outcome)
    result['used_tools'] = [step['tool'] for step in steps]
    return result
