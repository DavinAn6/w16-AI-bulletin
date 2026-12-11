// 작성 화면: 폼 내용을 POST /api/posts로 보내고, 저장되면 새 글 상세로 이동한다.

const postForm = document.getElementById("post-form");
const errorBox = document.getElementById("error");

postForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = postForm.querySelector("button");
  button.disabled = true; // 요청 중 두 번 눌러 중복 저장되는 것을 막는다.
  hideError(errorBox);

  // form.title은 입력창이 아니라 폼의 title 속성이라서, 입력값은 form.elements로 읽는다.
  const fields = postForm.elements;
  // 쉼표로 나누기만 한다. 공백, #, 대소문자, 중복 정리는 서버가 한다.
  const tags = fields.tags.value.split(",").filter((tag) => tag.trim() !== "");

  try {
    const post = await api("/api/posts", {
      method: "POST",
      body: JSON.stringify({
        author: fields.author.value,
        title: fields.title.value,
        body: fields.body.value,
        tags,
      }),
    });
    location.href = `post.html?id=${post.id}`;
  } catch (error) {
    // 실패하면 입력한 내용은 그대로 두고 메시지만 보여준다.
    showError(errorBox, error.message);
    button.disabled = false;
  }
});
