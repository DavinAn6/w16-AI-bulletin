const $ = (selector) => document.querySelector(selector);
let routeVersion = 0;
let currentPost = null;
let savedWarning = '';
let ragController = null;

async function api(path, options = {}) {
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

function message(element, text = '', error = false) {
  element.textContent = text;
  element.hidden = !text;
  element.classList.toggle('error', error);
}

function date(value) {
  return new Intl.DateTimeFormat('ko-KR', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value));
}

function tags(container, values) {
  container.replaceChildren();
  for (const value of values) {
    const span = document.createElement('span');
    span.className = 'tag';
    span.textContent = value;
    container.append(span);
  }
}

function empty(container, text) {
  const paragraph = document.createElement('p');
  paragraph.className = 'empty-state';
  paragraph.textContent = text;
  container.replaceChildren(paragraph);
}

function renderComments(post) {
  $('#comment-count').textContent = post.comments.length;
  $('#comments').replaceChildren();
  for (const comment of post.comments) {
    const node = $('#comment-template').content.cloneNode(true);
    node.querySelector('.meta').textContent = `${comment.author} · ${date(comment.created_at)}`;
    node.querySelector('.prose').textContent = comment.body;
    $('#comments').append(node);
  }
  if (!post.comments.length) empty($('#comments'), '아직 답변이 없어요. 첫 경험을 나눠 주세요.');
}

async function navigate() {
  const version = ++routeVersion;
  const route = location.hash.slice(1) || 'posts';
  const isDetail = route.startsWith('posts/');
  const view = isDetail ? 'detail' : ['posts', 'write', 'assistant'].includes(route) ? route : 'posts';
  if (view !== 'assistant' && ragController) {
    ragController.abort();
    ragController = null;
    $('#rag-submit').disabled = false;
    $('#rag-submit').textContent = 'AI에게 물어보기 →';
    $('#rag-form').removeAttribute('aria-busy');
    $('#rag-loading').hidden = true;
  }
  currentPost = null;
  message($('#notice'));
  $('#summarize-post').disabled = true;
  $('#summarize-post').textContent = 'AI 요약';
  $('#summary-result').hidden = true;
  message($('#summary-error'));
  for (const name of ['posts', 'detail', 'write', 'assistant']) $(`#${name}-view`).hidden = name !== view;
  for (const link of document.querySelectorAll('[data-nav]')) {
    if (link.dataset.nav === (isDetail ? 'posts' : view)) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  if (view === 'write' || view === 'assistant') return;
  try {
    if (view === 'posts') {
      $('#post-count').textContent = '';
      empty($('#post-list'), '이웃의 질문을 불러오고 있어요…');
      const data = await api('/posts');
      if (version !== routeVersion) return;
      $('#post-count').textContent = data.posts.length;
      $('#post-list').replaceChildren();
      for (const post of data.posts) {
        const node = $('#post-template').content.cloneNode(true);
        tags(node.querySelector('.tags'), post.tags);
        const link = node.querySelector('.post-link');
        link.textContent = post.title;
        link.href = `#posts/${encodeURIComponent(post.id)}`;
        node.querySelector('.excerpt').textContent = post.body;
        node.querySelector('.meta').textContent = `${post.author} · ${date(post.created_at)}`;
        node.querySelector('.comment-label').textContent = `댓글 ${post.comments.length}`;
        $('#post-list').append(node);
      }
      if (!data.posts.length) empty($('#post-list'), '아직 질문이 없어요. 첫 질문을 남겨 보세요!');
    } else {
      $('#detail-title').textContent = '질문을 불러오고 있어요…';
      $('#detail-tags').replaceChildren();
      $('#detail-body').textContent = '';
      $('#detail-meta').textContent = '';
      $('#comments').replaceChildren();
      $('#comment-count').textContent = '';
      $('#comment-form').hidden = true;
      $('#comment-form').reset();
      message($('#comment-error'));
      const identifier = route.slice('posts/'.length);
      const post = await api(`/posts/${encodeURIComponent(identifier)}`);
      if (version !== routeVersion) return;
      currentPost = post;
      $('#summarize-post').disabled = false;
      tags($('#detail-tags'), post.tags);
      $('#detail-title').textContent = post.title;
      $('#detail-meta').textContent = `${post.author} · ${date(post.created_at)}`;
      $('#detail-body').textContent = post.body;
      renderComments(post);
      $('#comment-form').hidden = false;
      if (savedWarning) {
        message($('#notice'), savedWarning);
        savedWarning = '';
      }
    }
  } catch (error) {
    if (version !== routeVersion) return;
    message($('#notice'), error.message, true);
    if (view === 'posts') empty($('#post-list'), '목록을 불러오지 못했어요. 위의 새로고침으로 다시 시도해 주세요.');
    else $('#detail-title').textContent = '질문을 불러오지 못했어요';
  }
}

$('#post-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type=submit]');
  if (button.disabled) return;
  const values = new FormData(form);
  const post = Object.fromEntries(values);
  post.tags = values.get('tags').split(',').map((tag) => tag.trim()).filter(Boolean);
  message($('#post-error'));
  button.disabled = true;
  button.textContent = '저장 중…';
  try {
    const result = await api('/posts', { method: 'POST', body: JSON.stringify(post) });
    form.reset();
    savedWarning = result.index_warning || '';
    location.hash = `posts/${result.id}`;
  } catch (error) {
    message($('#post-error'), error.message, true);
  } finally {
    button.disabled = false;
    button.textContent = '질문 올리기 →';
  }
});

$('#comment-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type=submit]');
  const post = currentPost;
  const version = routeVersion;
  if (!post || button.disabled) return;
  message($('#comment-error'));
  button.disabled = true;
  button.textContent = '등록 중…';
  try {
    const comment = await api(`/posts/${post.id}/comments`, {
      method: 'POST', body: JSON.stringify(Object.fromEntries(new FormData(form))),
    });
    if (version !== routeVersion) return;
    post.comments.push(comment);
    renderComments(post);
    $('#comment-body').value = '';
    $('#summary-result').hidden = true;
    message($('#notice'), comment.index_warning || '댓글을 등록했어요. 경험을 나눠 주셔서 고마워요.');
  } catch (error) {
    if (version === routeVersion) message($('#comment-error'), error.message, true);
  } finally {
    button.disabled = false;
    button.textContent = '댓글 등록';
  }
});

$('#summarize-post').addEventListener('click', async () => {
  const post = currentPost;
  const version = routeVersion;
  const button = $('#summarize-post');
  if (!post || button.disabled) return;
  const commentCount = post.comments.length;
  button.disabled = true;
  button.textContent = '요약 중…';
  message($('#summary-error'));
  $('#summary-result').hidden = true;
  try {
    const result = await api(`/posts/${post.id}/summary`, {method: 'POST'});
    if (version !== routeVersion || post.comments.length !== commentCount) return;
    $('#summary-text').textContent = result.summary;
    $('#summary-note').textContent = result.truncated
      ? '내용이 길어 앞부분만 요약했어요. 원문과 댓글 전체를 함께 확인해 주세요.'
      : 'AI가 작성한 요약이에요. 정확한 맥락은 원문과 댓글에서 확인해 주세요.';
    $('#summary-result').hidden = false;
  } catch (error) {
    if (version === routeVersion) message($('#summary-error'), error.message, true);
  } finally {
    if (version === routeVersion) {
      button.disabled = false;
      button.textContent = 'AI 요약';
    }
  }
});

$('#rag-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const button = $('#rag-submit');
  if (button.disabled) return;
  const question = $('#ai-question').value.trim();
  const controller = new AbortController();
  ragController = controller;
  button.disabled = true;
  button.textContent = '답변 작성 중…';
  $('#rag-form').setAttribute('aria-busy', 'true');
  $('#rag-loading').hidden = false;
  $('#rag-result').hidden = true;
  message($('#rag-error'));
  try {
    const result = await api('/rag/ask', {
      method: 'POST', body: JSON.stringify({question}), signal: controller.signal,
    });
    if (ragController !== controller) return;
    $('#rag-question-text').textContent = `나의 질문 · ${question}`;
    $('#rag-answer').textContent = result.answer;
    $('#rag-evidence-status').textContent = result.insufficient_evidence ? '근거 부족' : '게시판 기반 답변';
    $('#rag-references').replaceChildren();
    for (const reference of result.references) {
      const item = document.createElement('li');
      const link = document.createElement('a');
      link.href = `#posts/${encodeURIComponent(reference.post_id)}`;
      link.textContent = `${reference.title} →`;
      const id = document.createElement('span');
      id.className = 'reference-id';
      id.textContent = `게시글 ID: ${reference.post_id}`;
      item.append(link, id);
      $('#rag-references').append(item);
    }
    $('#rag-no-references').hidden = result.references.length > 0;
    $('#rag-result').hidden = false;
  } catch (error) {
    if (ragController === controller) message($('#rag-error'), error.message, true);
  } finally {
    if (ragController === controller) {
      ragController = null;
      button.disabled = false;
      button.textContent = 'AI에게 물어보기 →';
      $('#rag-form').removeAttribute('aria-busy');
      $('#rag-loading').hidden = true;
    }
  }
});

$('#refresh-posts').addEventListener('click', navigate);
window.addEventListener('hashchange', () => { navigate(); window.scrollTo(0, 0); });
navigate();
