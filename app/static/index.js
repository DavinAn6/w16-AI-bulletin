// 목록 화면: GET /api/posts 결과를 글마다 카드 하나로 그린다.

const postList = document.getElementById("post-list");
const errorBox = document.getElementById("error");

function renderRow(post) {
  const item = el("li", "", "post-card");

  const top = el("div", "", "post-card-top");
  const link = el("a", post.title, "post-title");
  link.href = `post.html?id=${post.id}`;
  const comments = el("span", "", "pill");
  comments.append(commentIcon(), el("span", post.comment_count));
  comments.setAttribute("aria-label", `댓글 ${post.comment_count}개`);
  top.append(link, comments);

  const meta = el("div", "", "meta");
  meta.append(el("span", post.author, "name"), el("span", formatDate(post.created_at)));

  item.append(top, tagList(post.tags), meta);
  return item;
}

// index.html?tag=rag 로 들어오면 그 태그 글만 보여준다.
const tag = new URLSearchParams(location.search).get("tag");

async function loadPosts() {
  const path = tag ? `/api/posts?tag=${encodeURIComponent(tag)}` : "/api/posts";
  if (tag) {
    document.getElementById("list-label").textContent = `#${tag} 게시글`;
    document.getElementById("clear-filter").hidden = false;
  }

  try {
    const posts = await api(path);
    document.getElementById("post-count").textContent = posts.length;
    postList.replaceChildren(...posts.map(renderRow));
    if (posts.length === 0) {
      const message = tag ? "이 태그가 붙은 게시글이 없습니다." : "아직 게시글이 없습니다.";
      postList.append(el("li", message, "empty"));
    }
  } catch (error) {
    showError(errorBox, error.message);
  }
}

loadPosts();
