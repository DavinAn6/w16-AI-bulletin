import { $, api, message, renderOptions, renderReferences } from './common.js';

let assistantController = null;

export function initAssistant() {
  $('#assistant-form').addEventListener('submit', submitQuestion);
}

function setLoading(active) {
  $('#assistant-submit').disabled = active;
  $('#assistant-submit').textContent = active ? '답변 작성 중…' : 'AI에게 물어보기 →';
  $('#assistant-form').setAttribute('aria-busy', String(active));
  $('#assistant-loading').hidden = !active;
}

export function cancelAssistant() {
  assistantController?.abort();
  assistantController = null;
  setLoading(false);
}

function renderAnswer(question, result) {
  $('#assistant-question-text').textContent = `나의 질문 · ${question}`;
  $('#assistant-answer').textContent = result.answer;
  $('#assistant-evidence-status').textContent = result.errors.length ? '실행 오류' :
    result.termination_reason === 'needs_input' ? '추가 입력 필요' :
    result.insufficient_evidence ? '근거 부족' : '점검 완료';
  renderOptions('assistant', result);
  renderReferences($('#assistant-references'), result.references, { showId: true });
  $('#assistant-no-references').hidden = result.references.length > 0;
  $('#assistant-result').hidden = false;
}

async function submitQuestion(event) {
  event.preventDefault();
  if (assistantController) return;
  const question = $('#ai-question').value.trim();
  const controller = new AbortController();
  assistantController = controller;
  setLoading(true);
  $('#assistant-result').hidden = true;
  message($('#assistant-error'));
  try {
    const result = await api('/agent/run', {
      method: 'POST', body: JSON.stringify({message: question, post_id: $('#assistant-post-id').value.trim() || undefined}), signal: controller.signal,
    });
    if (assistantController !== controller) return;
    renderAnswer(question, result);
  } catch (error) {
    if (assistantController === controller) message($('#assistant-error'), error.message, true);
  } finally {
    if (assistantController === controller) {
      assistantController = null;
      setLoading(false);
    }
  }
}
