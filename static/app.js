// 해시 라우팅 하나로 화면 4개를 처리하는 최소 프론트엔드
const $app = document.getElementById("app");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const tags = (ts) => (ts || []).map((t) => `<span class="tag">${esc(t)}</span>`).join("");
const date = (s) => (s || "").replace("T", " ").slice(0, 16);

async function api(path, options = {}) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...options });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

// AI 응답을 보여주는 공통 함수 (응답 형식이 정해지면 원하는 대로 바꾸세요)
function renderAi(el, data) {
  let html = "";
  if (data.answer) html += `<div>${esc(data.answer)}</div>`;
  if (data.summary) html += `<div>${esc(data.summary)}</div>`;
  if (data.sources?.length) html += `<p><b>참고 게시글</b></p><ul>${data.sources.map((s) => `<li><a href="#/post/${s.id}">#${s.id} ${esc(s.title)}</a>${s.score != null ? ` <span class="meta">(${Number(s.score).toFixed(3)})</span>` : ""}</li>`).join("")}</ul>`;
  if (data.tools_used?.length) html += `<p class="meta">사용한 tool: ${data.tools_used.map(esc).join(", ")}</p>`;
  if (!html) html = `<pre>${esc(JSON.stringify(data, null, 2))}</pre>`;
  el.innerHTML = html;
}

async function runAi(button, el, fn) {
  button.disabled = true;
  el.style.display = "block";
  el.textContent = "AI가 생각하는 중...";
  try { renderAi(el, await fn()); }
  catch (e) { el.innerHTML = `<span class="error">${esc(e.message)}</span>`; }
  finally { button.disabled = false; }
}

// ───────── 게시글 목록 ─────────
async function listView() {
  const posts = await api("/api/posts");
  $app.innerHTML = `
    <h2>게시글 목록 (${posts.length})</h2>
    <table>
      <tr><th>#</th><th>제목</th><th>작성자</th><th>태그</th><th>작성일</th></tr>
      ${posts.map((p) => `
        <tr>
          <td>${p.id}</td>
          <td><a href="#/post/${p.id}">${esc(p.title)}</a> <span class="meta">[${p.comment_count}]</span></td>
          <td>${esc(p.author)}</td>
          <td>${tags(p.tags)}</td>
          <td class="meta">${date(p.created_at)}</td>
        </tr>`).join("")}
    </table>`;
}

// ───────── 게시글 상세 ─────────
async function detailView(id) {
  const p = await api(`/api/posts/${id}`);
  $app.innerHTML = `
    <div class="card">
      <h2>${esc(p.title)}</h2>
      <div class="meta">#${p.id} · ${esc(p.author)} · ${date(p.created_at)}</div>
      <div>${tags(p.tags)}</div>
      <p class="body">${esc(p.body)}</p>
      <button id="summary-btn">AI 요약</button>
      <div id="summary" class="ai-box" style="display:none"></div>
    </div>
    <div class="card">
      <h3>댓글 ${p.comments.length}</h3>
      ${p.comments.map((c) => `<div class="comment"><b>${esc(c.author)}</b> <span class="meta">${date(c.created_at)}</span><div class="body">${esc(c.body)}</div></div>`).join("")}
      <form id="comment-form">
        <input name="author" placeholder="작성자">
        <input name="body" placeholder="댓글 내용" required>
        <button>댓글 작성</button>
      </form>
    </div>`;
  document.getElementById("summary-btn").onclick = (e) =>
    runAi(e.target, document.getElementById("summary"), () => api(`/api/posts/${id}/summary`, { method: "POST" }));
  document.getElementById("comment-form").onsubmit = async (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    await api(`/api/posts/${id}/comments`, { method: "POST", body: JSON.stringify(Object.fromEntries(f)) });
    detailView(id);
  };
}

// ───────── 게시글 작성 (+ AI로 점검) ─────────
function writeView() {
  $app.innerHTML = `
    <div class="card">
      <h2>글쓰기</h2>
      <form id="write-form">
        <input name="author" placeholder="작성자">
        <input name="title" placeholder="제목" required>
        <textarea name="body" placeholder="본문" required></textarea>
        <input name="tags" placeholder="태그 (쉼표로 구분)">
        <div class="row">
          <button type="button" id="check-btn" class="secondary">AI로 점검</button>
          <button>저장</button>
        </div>
      </form>
      <div id="check" class="ai-box" style="display:none"></div>
    </div>`;
  const form = document.getElementById("write-form");
  document.getElementById("check-btn").onclick = (e) => {
    const f = Object.fromEntries(new FormData(form));
    runAi(e.target, document.getElementById("check"), () =>
      api("/api/agent/run", { method: "POST", body: JSON.stringify({
        input: `다음 초안을 게시판에 올려도 될지 점검해줘.\n제목: ${f.title}\n본문: ${f.body}`,
        title: f.title, body: f.body, type_hint: "duplicate_check",
      }) }));
  };
  form.onsubmit = async (e) => {
    e.preventDefault();
    const { id } = await api("/api/posts", { method: "POST", body: JSON.stringify(Object.fromEntries(new FormData(form))) });
    location.hash = `#/post/${id}`;
  };
}

// ───────── AI 도우미 ─────────
function assistantView() {
  $app.innerHTML = `
    <div class="card">
      <h2>AI 도우미</h2>
      <textarea id="q" style="min-height:80px" placeholder="예: 프로세스와 스레드 차이를 설명한 글을 찾아줘"></textarea>
      <div class="row">
        <button id="rag-btn">RAG 질문</button>
        <button id="agent-btn" class="secondary">Agent 실행</button>
      </div>
      <div id="answer" class="ai-box" style="display:none"></div>
    </div>`;
  const q = () => document.getElementById("q").value.trim();
  const out = document.getElementById("answer");
  document.getElementById("rag-btn").onclick = (e) =>
    runAi(e.target, out, () => api("/api/rag/ask", { method: "POST", body: JSON.stringify({ question: q() }) }));
  document.getElementById("agent-btn").onclick = (e) =>
    runAi(e.target, out, () => api("/api/agent/run", { method: "POST", body: JSON.stringify({ input: q() }) }));
}

async function route() {
  const hash = location.hash || "#/";
  try {
    const m = hash.match(/^#\/post\/(\d+)/);
    if (m) await detailView(m[1]);
    else if (hash === "#/write") writeView();
    else if (hash === "#/assistant") assistantView();
    else await listView();
  } catch (e) {
    $app.innerHTML = `<p class="error">${esc(e.message)}</p>`;
  }
}
window.addEventListener("hashchange", route);
route();
