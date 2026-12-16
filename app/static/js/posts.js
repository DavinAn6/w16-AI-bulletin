import { $, api, date, empty, message, parseTags, tags } from './common.js';

let routeVersion = 0;
let currentPost = null;
let savedWarning = '';

export function initPosts() {
  $('#post-form').addEventListener('submit', createPost);
  $('#comment-form').addEventListener('submit', addComment);
  $('#summarize-post').addEventListener('click', summarizePost);
}

export function resetPosts() {
  routeVersion++;
  currentPost = null;
  $('#summarize-post').disabled = true;
  $('#summarize-post').textContent = 'AI 요약';
  $('#summary-result').hidden = true;
  message($('#summary-error'));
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

export async function showPosts() {
  const version = routeVersion;
  try {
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
  } catch (error) {
    if (version !== routeVersion) return;
    message($('#notice'), error.message, true);
    empty($('#post-list'), '목록을 불러오지 못했어요. 위의 새로고침으로 다시 시도해 주세요.');
  }
}

export async function showDetail(identifier) {
  const version = routeVersion;
  try {
    $('#detail-title').textContent = '질문을 불러오고 있어요…';
    $('#detail-tags').replaceChildren();
    $('#detail-body').textContent = '';
    $('#detail-meta').textContent = '';
    $('#comments').replaceChildren();
    $('#comment-count').textContent = '';
    $('#comment-form').hidden = true;
    $('#comment-form').reset();
    message($('#comment-error'));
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
  } catch (error) {
    if (version !== routeVersion) return;
    message($('#notice'), error.message, true);
    $('#detail-title').textContent = '질문을 불러오지 못했어요';
  }
}

async function createPost(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('[type=submit]');
  if (button.disabled) return;
  const values = new FormData(form);
  const post = Object.fromEntries(values);
  post.tags = parseTags(post.tags);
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
}

async function addComment(event) {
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
}

async function summarizePost() {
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
}
