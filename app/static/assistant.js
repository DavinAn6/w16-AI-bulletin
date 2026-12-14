// AI 도우미 화면: 질문을 POST /api/rag/ask로 보내고, 답변과 참고 게시글(Source)을 그린다.

const askForm = document.getElementById("ask-form");
const errorBox = document.getElementById("error");

// 답변과 제목도 LLM·사용자가 만든 텍스트라서 innerHTML이 아니라 textContent(el)로 넣는다.
function render(result) {
  document.getElementById("insufficient").hidden = !result.insufficient_evidence;
  document.getElementById("answer").textContent = result.answer;

  const items = result.sources.map((source) => {
    const link = el("a", "", "source");
    link.href = `post.html?id=${source.id}`;
    link.append(el("span", `#${source.id}`, "source-id"), el("span", source.title));
    const item = el("li");
    item.append(link);
    return item;
  });
  document.getElementById("source-list").replaceChildren(...items);
  document.getElementById("source-count").textContent = result.sources.length;
  document.getElementById("source-section").hidden = result.sources.length === 0;

  document.getElementById("result").hidden = false;
}

askForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = askForm.querySelector("button");
  // 검색과 생성에 몇 초 걸린다. 그동안 다시 눌러 요청이 겹치지 않게 막는다.
  button.disabled = true;
  button.textContent = "답변 생성 중…";
  hideError(errorBox);

  try {
    const result = await api("/api/rag/ask", {
      method: "POST",
      body: JSON.stringify({ question: askForm.elements.question.value }),
    });
    render(result);
  } catch (error) {
    // 실패하면 질문은 그대로 두고 메시지만 보여준다. 이전 답변은 남겨 둔다.
    showError(errorBox, error.message);
  } finally {
    button.disabled = false;
    button.textContent = "질문하기";
  }
});
