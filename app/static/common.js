// 모든 화면이 함께 쓰는 함수: API 호출, 오류 표시, 날짜 표시, 요소 생성

// API를 호출하고 JSON을 돌려준다. 실패하면 서버의 detail을 메시지로 담아 예외를 던진다.
async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json" },
  });
  let data = null;
  try {
    data = await response.json();
  } catch {
    // 서버 내부 오류처럼 JSON이 아닌 응답이 올 수 있다.
  }
  if (!response.ok) {
    throw new Error(errorMessage(response.status, data));
  }
  return data;
}

// FastAPI 오류의 detail은 문자열(404 등) 또는 검증 오류 배열(422)이다.
function errorMessage(status, data) {
  const detail = data?.detail;
  if (typeof detail === "string") {
    return detail;
  }
  if (Array.isArray(detail)) {
    return detail
      .map((error) => `${error.loc.slice(1).join(".")}: ${error.msg}`)
      .join("\n");
  }
  return `요청을 처리하지 못했습니다. (${status})`;
}

function showError(box, message) {
  box.textContent = message;
  box.hidden = false;
}

function hideError(box) {
  box.textContent = "";
  box.hidden = true;
}

// "2026-12-11T14:30:00" -> "2026-12-11 14:30"
function formatDate(iso) {
  return iso.slice(0, 16).replace("T", " ");
}

// 사용자 입력은 항상 textContent로 넣는다. innerHTML을 쓰면 입력한 HTML이 실행될 수 있다(XSS).
function el(tag, text = "", className = "") {
  const element = document.createElement(tag);
  element.textContent = text;
  if (className) {
    element.className = className;
  }
  return element;
}

// 같은 문자열은 항상 같은 색 번호(0~5)를 받도록 글자 코드를 더해 나눈다.
function colorIndex(text) {
  let sum = 0;
  for (const char of text) {
    sum += char.codePointAt(0);
  }
  return sum % 6;
}

// 태그를 누르면 그 태그로 필터한 목록(index.html?tag=...)으로 이동한다.
function tagList(tags) {
  const box = el("div", "", "tags");
  for (const tag of tags) {
    const link = el("a", `#${tag}`, `tag tone-${colorIndex(tag)}`);
    link.href = `index.html?tag=${encodeURIComponent(tag)}`;
    box.append(link);
  }
  return box;
}

// 말풍선 아이콘. 고정된 도형이라 사용자 입력과 무관하다.
function commentIcon() {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", "M2.5 3.5h11v7h-6l-3 2.5v-2.5h-2z");
  svg.append(path);
  return svg;
}
