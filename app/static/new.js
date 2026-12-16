// 작성 화면: 폼 내용을 POST /api/posts로 보내고, 저장되면 새 글 상세로 이동한다.
// "AI로 점검"은 저장하지 않고 Agent(duplicate_check)만 실행한다. 저장은 저장 버튼으로만 한다.

const postForm = document.getElementById("post-form");
const errorBox = document.getElementById("error");
// 버튼이 둘이라서 저장 버튼을 type으로 명시해 찾는다.
const saveButton = postForm.querySelector('button[type="submit"]');
const checkButton = document.getElementById("check-button");
const checkSection = document.getElementById("check-section");
const staleNotice = document.getElementById("check-stale");
const fields = postForm.elements;

// 마지막으로 점검한 제목과 본문. 이후 입력이 달라지면 결과가 오래됐다고 알린다.
let checked = null;

postForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  saveButton.disabled = true; // 요청 중 두 번 눌러 중복 저장되는 것을 막는다.
  hideError(errorBox);

  // form.title은 입력창이 아니라 폼의 title 속성이라서, 입력값은 form.elements로 읽는다.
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
    saveButton.disabled = false;
  }
});

checkButton.addEventListener("click", async () => {
  const draft = { title: fields.title.value, body: fields.body.value };
  // 점검 중에 내용이 바뀌면 결과가 어느 내용 기준인지 모호해지므로 입력과 버튼을 잠근다.
  setLocked(true);
  checkButton.textContent = "점검 중…";
  hideError(errorBox);

  try {
    const data = await runAgent({ type: "duplicate_check", draft });
    checked = draft;
    renderAgentResult(document.getElementById("check-result"), data, {
      onApplyTitle(title) {
        fields.title.value = title;
        // AI가 제안한 제목을 적용한 것은 결과와 어긋나지 않으므로 기준값도 함께 바꾼다.
        checked.title = title;
        updateStale();
      },
      onApplyTags(tags) {
        fields.tags.value = tags.join(", ");
      },
    });
    checkSection.hidden = false;
    updateStale();
  } catch (error) {
    // 입력 검증(422)이나 서버 오류. 이전 점검 결과는 그대로 둔다.
    showError(errorBox, error.message);
  } finally {
    setLocked(false);
    checkButton.textContent = "AI로 점검";
  }
});

// Tag는 점검 입력이 아니라서 보지 않는다.
fields.title.addEventListener("input", updateStale);
fields.body.addEventListener("input", updateStale);

function updateStale() {
  staleNotice.hidden =
    checked === null ||
    (fields.title.value === checked.title && fields.body.value === checked.body);
}

function setLocked(locked) {
  fields.title.disabled = locked;
  fields.body.disabled = locked;
  saveButton.disabled = locked;
  checkButton.disabled = locked;
}
