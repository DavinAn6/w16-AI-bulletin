// AI 도우미 화면: 자유 입력을 POST /api/agent/run으로 보낸다. Agent가 요청 유형을 분류해 실행한다.
// 질문 답변(question)은 기존 rag.answer() 결과가 그대로 와서 답변과 참고 게시글을 그린다.

const askForm = document.getElementById("ask-form");
const errorBox = document.getElementById("error");

askForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = askForm.querySelector("button");
  // 분류, 검색, 생성에 몇 초 걸린다. 그동안 다시 눌러 요청이 겹치지 않게 막는다.
  button.disabled = true;
  button.textContent = "처리 중…";
  hideError(errorBox);

  try {
    const data = await runAgent({ message: askForm.elements.message.value });
    const result = document.getElementById("result");
    renderAgentResult(result, data);
    result.hidden = false;
  } catch (error) {
    // 실패하면 입력은 그대로 두고 메시지만 보여준다. 이전 결과는 남겨 둔다.
    showError(errorBox, error.message);
  } finally {
    button.disabled = false;
    button.textContent = "보내기";
  }
});
