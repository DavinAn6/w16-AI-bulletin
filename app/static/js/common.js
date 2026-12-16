export const $ = (selector) => document.querySelector(selector);

export async function api(path, options = {}) {
  let response;
  try {
    response = await fetch(`/api${path}`, {
      ...options,
      headers: { 'Content-Type': 'application/json', ...options.headers },
    });
  } catch {
    throw new Error('서버에 연결할 수 없어요. 연결 상태를 확인한 뒤 다시 시도해 주세요.');
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new Error(data?.error?.message || '요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.');
  return data;
}

export function message(element, text = '', error = false) {
  element.textContent = text;
  element.hidden = !text;
  element.classList.toggle('error', error);
}

export function date(value) {
  return new Intl.DateTimeFormat('ko-KR', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value));
}

export function tags(container, values) {
  container.replaceChildren();
  for (const value of values) {
    const span = document.createElement('span');
    span.className = 'tag';
    span.textContent = value;
    container.append(span);
  }
}

export function empty(container, text) {
  const paragraph = document.createElement('p');
  paragraph.className = 'empty-state';
  paragraph.textContent = text;
  container.replaceChildren(paragraph);
}

export function parseTags(value) {
  return value.split(',').map(tag => tag.trim()).filter(Boolean);
}

export function renderReferences(list, references, { showId = false } = {}) {
  list.replaceChildren();
  for (const ref of references) {
    const item = document.createElement('li');
    const link = document.createElement('a');
    link.href = '#posts/' + encodeURIComponent(ref.post_id);
    link.textContent = (showId ? '' : '관련 글 · ') + ref.title + ' →';
    item.append(link);
    if (showId) {
      const id = document.createElement('span');
      id.className = 'reference-id';
      id.textContent = '게시글 ID: ' + ref.post_id;
      item.append(id);
    }
    list.append(item);
  }
}

export function renderOptions(prefix, result, { onApplyTitle, onApplyTag } = {}) {
  const box = $('#' + prefix + '-options');
  box.replaceChildren();
  $('#' + prefix + '-tools').textContent = '사용 도구 · ' + (result.used_tools.join(' → ') || '없음');
  const proposal = result.suggestion;
  if (!proposal) return;
  function line(text) {
    const p = document.createElement('p');
    p.className = 'prose';
    p.textContent = text;
    box.append(p);
  }
  function option(label, apply) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'button secondary';
    button.textContent = label;
    button.onclick = () => {
      if (apply() !== false) button.disabled = true;
    };
    box.append(button);
  }
  if (proposal.duplicate) {
    const levels = {high:'높음', medium:'보통', low:'낮음', unknown:'판단 보류'};
    line('중복 가능성 · ' + levels[proposal.duplicate]);
    line(proposal.action === 'comment' ? '기존 글에 댓글로 질문해 보세요.' : '새 질문으로 올려 보세요.');
  }
  line('추천 제목 · ' + proposal.title);
  if (onApplyTitle) option('제목 적용', () => onApplyTitle(proposal.title));
  line(proposal.tags.length ? '추천 태그' : '추가로 추천할 태그가 없어요.');
  if (!onApplyTag) return tags(box.appendChild(document.createElement('div')), proposal.tags);
  for (const tag of proposal.tags) option('+ ' + tag, () => onApplyTag(tag));
}
