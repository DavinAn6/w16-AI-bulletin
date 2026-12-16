import { $, api, message, parseTags, renderOptions, renderReferences } from './common.js';

let reviewController = null;

export function initReview() {
  for (const field of ['title', 'body', 'tags']) $('#post-' + field).addEventListener('input', cancelReview);
  $('#post-form').addEventListener('reset', cancelReview);
  $('#review').addEventListener('click', reviewDraft);
}

export function cancelReview() {
  reviewController?.abort();
  reviewController = null;
  $('#review').disabled = false;
  $('#review-result').hidden = true;
  message($('#review-status'));
}

function draftTags() {
  return parseTags($('#post-tags').value);
}

function applyTitle(title) {
  $('#post-title').value = title;
}

function applyTag(tag) {
  const values = draftTags();
  if (values.includes(tag)) return;
  if (values.length >= 10) {
    message($('#review-status'), '태그는 최대 10개까지 입력할 수 있어요.', true);
    return false;
  }
  $('#post-tags').value = [...values, tag].join(', ');
}

async function reviewDraft() {
  if (reviewController) return;
  const title = $('#post-title').value.trim();
  const body = $('#post-body').value.trim();
  if (!body) return message($('#review-status'), '점검할 내용을 먼저 작성해 주세요.', true);
  const controller = new AbortController();
  reviewController = controller;
  $('#review').disabled = true;
  $('#review-result').hidden = true;
  message($('#review-status'), '비슷한 질문을 비교하고 있어요…');
  try {
    const result = await api('/agent/run', {
      method: 'POST', signal: controller.signal,
      body: JSON.stringify({mode: 'review', message: '새 글 중복 여부와 제목, 태그를 점검해 주세요.',
        title: title || undefined, body, tags: draftTags()}),
    });
    if (reviewController !== controller) return;
    message($('#review-status'));
    $('#review-heading').textContent = result.errors.length ? '점검을 마치지 못했어요' : 'AI 점검 결과';
    $('#review-answer').textContent = result.answer;
    renderReferences($('#review-links'), result.references);
    renderOptions('review', result, { onApplyTitle: applyTitle, onApplyTag: applyTag });
    $('#review-result').hidden = false;
  } catch (error) {
    if (reviewController === controller) message($('#review-status'), error.message, true);
  } finally {
    if (reviewController === controller) {
      reviewController = null;
      $('#review').disabled = false;
    }
  }
}
