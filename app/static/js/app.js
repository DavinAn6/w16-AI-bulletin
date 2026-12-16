import { $, message } from './common.js';
import { initPosts, resetPosts, showPosts, showDetail } from './posts.js';
import { initAssistant, cancelAssistant } from './assistant.js';
import { initReview, cancelReview } from './review.js';

function navigate() {
  const route = location.hash.slice(1) || 'posts';
  const isDetail = route.startsWith('posts/');
  const view = isDetail ? 'detail' : ['posts', 'write', 'assistant'].includes(route) ? route : 'posts';
  resetPosts();
  cancelReview();
  if (view !== 'assistant') cancelAssistant();
  message($('#notice'));
  for (const name of ['posts', 'detail', 'write', 'assistant']) $(`#${name}-view`).hidden = name !== view;
  for (const link of document.querySelectorAll('[data-nav]')) {
    if (link.dataset.nav === (isDetail ? 'posts' : view)) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  if (view === 'posts') showPosts();
  if (isDetail) showDetail(route.slice('posts/'.length));
}

initPosts();
initAssistant();
initReview();
$('#refresh-posts').addEventListener('click', navigate);
window.addEventListener('hashchange', () => { navigate(); window.scrollTo(0, 0); });
navigate();
