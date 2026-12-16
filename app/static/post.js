// 상세 화면: post.html?id=3 에서 id를 읽어 GET /api/posts/3 결과를 그리고, 댓글을 작성한다.

const postId = new URLSearchParams(location.search).get("id");
const errorBox = document.getElementById("error");
const commentForm = document.getElementById("comment-form");
const commentError = document.getElementById("comment-error");

// 상세 화면을 그리는 함수는 이것 하나다. 댓글 작성 후에도 다시 불러와 이 함수로 그린다.
function render(post) {
  document.title = `${post.title} - AI 게시판`;
  document.getElementById("post-title").textContent = post.title;
  document
    .getElementById("post-meta")
    .replaceChildren(el("span", post.author, "name"), el("span", formatDate(post.created_at)));
  document.getElementById("post-tags").replaceChildren(tagList(post.tags));
  document.getElementById("post-body").textContent = post.body;

  document.getElementById("comment-count").textContent = post.comments.length;
  const comments = post.comments.map((comment) => {
    const item = el("li", "", "comment");
    const meta = el("div", "", "meta");
    meta.append(el("span", comment.author, "name"), el("span", formatDate(comment.created_at)));
    item.append(meta, el("p", comment.body, "body"));
    return item;
  });
  document.getElementById("comment-list").replaceChildren(...comments);

  document.getElementById("post").hidden = false;
  document.getElementById("summary-section").hidden = false;
  document.getElementById("comment-section").hidden = false;
}

async function loadPost() {
  if (!postId) {
    showError(errorBox, "게시글 번호가 없습니다.");
    return;
  }
  try {
    render(await api(`/api/posts/${postId}`));
  } catch (error) {
    showError(errorBox, error.message);
  }
}

commentForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = commentForm.querySelector("button");
  button.disabled = true; // 요청 중 두 번 눌러 중복 저장되는 것을 막는다.
  hideError(commentError);

  const fields = commentForm.elements;
  try {
    await api(`/api/posts/${postId}/comments`, {
      method: "POST",
      body: JSON.stringify({
        author: fields.author.value,
        body: fields.body.value,
      }),
    });
    fields.body.value = "";
    await loadPost();
  } catch (error) {
    // 실패하면 입력한 내용은 그대로 두고 메시지만 보여준다.
    showError(commentError, error.message);
  } finally {
    button.disabled = false;
  }
});

// AI 요약: Agent(summarize)가 MCP get_post로 최신 본문과 댓글을 읽어 요약한다. 저장은 하지 않는다.
const summaryButton = document.getElementById("summary-button");
summaryButton.addEventListener("click", async () => {
  const summaryError = document.getElementById("summary-error");
  summaryButton.disabled = true;
  summaryButton.textContent = "요약 중…";
  hideError(summaryError);
  try {
    const data = await runAgent({ type: "summarize", post_id: Number(postId) });
    renderAgentResult(document.getElementById("summary-result"), data);
  } catch (error) {
    showError(summaryError, error.message);
  } finally {
    summaryButton.disabled = false;
    summaryButton.textContent = "AI 요약";
  }
});

loadPost();
