// Agent 결과 표시: 작성(AI로 점검), 상세(AI 요약), AI 도우미 화면이 함께 쓴다.
// 응답 구조는 PRD §10.10. 모델이 만든 문장과 제목은 모두 textContent(el)로 넣는다.

function runAgent(body) {
  return api("/api/agent/run", { method: "POST", body: JSON.stringify(body) });
}

const ASSESSMENT_LABELS = {
  likely: "중복 가능성 높음",
  partial: "일부 질문이 겹침",
  not_found: "확인한 글 중 중복 없음",
  unknown: "판단 불가 (원문을 읽지 못함)",
};
const ANSWER_LABELS = { yes: "같은 질문", partly: "일부 같음", no: "다른 질문" };
const READ_LABELS = { read: "원문 확인", failed: "조회 실패", not_read: "원문 미확인" };
const OUTCOME_LABELS = { ok: "성공", error: "실패", rejected: "거부" };

// options.onApplyTitle, options.onApplyTags: 작성 화면에서만 넘긴다. 있으면 적용 버튼을 그린다.
function renderAgentResult(container, data, options = {}) {
  const parts = [];
  if (data.message) {
    // partial은 결과와 함께, 나머지는 결과 대신 안내를 보여 준다.
    const tone = data.status === "failed" ? "error" : "notice";
    parts.push(el("p", data.message, tone));
  }
  if (data.result) {
    const render = RENDERERS[data.type];
    parts.push(...render(data.result, options));
  }
  if (data.tools.length > 0) {
    parts.push(toolTrace(data.tools));
  }
  container.replaceChildren(...parts);
}

const RENDERERS = {
  question(result) {
    const card = el("div", "", "card");
    if (result.insufficient_evidence) {
      card.append(el("p", "게시판에서 충분한 근거를 찾지 못했어요. 아래 답변은 근거가 부족하거나 일부만 답한 내용이에요.", "notice"));
    }
    card.append(el("p", result.answer, "body"));
    const blocks = [card];
    if (result.sources.length > 0) {
      blocks.push(section("참고 게시글", postLinks(result.sources)));
    }
    return blocks;
  },

  summarize(result) {
    const card = el("div", "", "card");
    card.append(
      postLinks([result.post]),
      el("p", `댓글 ${result.comment_count}개`, "meta"),
      el("p", result.summary, "body"),
    );
    return [section("AI 요약", card)];
  },

  writing_help(result, options) {
    return [suggestions(result, options), existingTags(result.existing_tags)];
  },

  duplicate_check(result, options) {
    const verdict = el("div", "", "card");
    let label = ASSESSMENT_LABELS[result.assessment];
    if (result.assessment === "not_found" && result.related_posts.length === 0) {
      label = "비슷한 글을 찾지 못함";
    }
    verdict.append(el("p", label, `verdict verdict-${result.assessment}`));
    verdict.append(el("p", recommendationText(result), "body"));
    if (result.search_truncated) {
      verdict.append(el("p", "글이 길어서 앞부분 2,000자만 검색에 썼어요. 뒤쪽 질문은 검색에 반영되지 않았을 수 있어요.", "notice"));
    }
    const blocks = [section("중복 판단과 추천", verdict)];
    if (result.related_posts.length > 0) {
      blocks.push(section("관련 게시글", relatedPosts(result.related_posts)));
    }
    blocks.push(suggestions(result, options));
    return blocks;
  },
};

function recommendationText(result) {
  if (result.recommendation === "withheld") {
    return `추천 보류: 관련 글의 원문을 확인하지 못했어요. ${result.recommendation_reason}`;
  }
  if (result.recommendation === "comment_on_existing") {
    return `#${result.target_post_id} 글에 댓글로 이어서 질문해 보세요. ${result.recommendation_reason}`;
  }
  return `새 글로 올려도 좋아요. ${result.recommendation_reason}`;
}

function relatedPosts(posts) {
  const list = el("ul", "", "source-list");
  for (const post of posts) {
    const item = el("li", "", "related");
    const status = [READ_LABELS[post.read_status]];
    if (post.same_core_question) {
      status.push(ANSWER_LABELS[post.same_core_question]);
    }
    item.append(postLinks([post]), el("p", status.join(" · "), "meta"));
    if (post.evidence) {
      item.append(el("p", post.evidence, "body"));
    }
    list.append(item);
  }
  return list;
}

function suggestions(result, options) {
  const card = el("div", "", "card suggestion");
  const titleRow = el("div", "", "suggestion-row");
  titleRow.append(el("span", "제목", "suggestion-label"), el("span", result.suggested_title));
  if (options.onApplyTitle) {
    titleRow.append(applyButton("제목 적용", () => options.onApplyTitle(result.suggested_title)));
  }
  const tagRow = el("div", "", "suggestion-row");
  const tags = result.suggested_tags.length > 0 ? result.suggested_tags.map((t) => `#${t}`).join(" ") : "없음";
  tagRow.append(el("span", "태그", "suggestion-label"), el("span", tags));
  if (options.onApplyTags && result.suggested_tags.length > 0) {
    tagRow.append(applyButton("태그 적용", () => options.onApplyTags(result.suggested_tags)));
  }
  card.append(titleRow, tagRow);
  return section("추천 제목과 태그", card);
}

function existingTags(tags) {
  const text = tags.length > 0 ? tags.map((t) => `#${t.name}`).join(" ") : "비슷한 글에서 찾은 태그가 없어요.";
  return section("게시판의 기존 태그 후보", el("p", text, "card body"));
}

// 링크는 응답의 ID와 제목(Tool 결과 값)으로 만든다.
function postLinks(posts) {
  const list = el("div", "", "source-list");
  for (const post of posts) {
    const link = el("a", "", "source");
    link.href = `post.html?id=${post.id}`;
    link.append(el("span", `#${post.id}`, "source-id"), el("span", post.title));
    list.append(link);
  }
  return list;
}

// 사용한 Tool: 실제 실행 기록이다. 누가 결정했는지(모델/코드)와 결과를 함께 보여 준다.
function toolTrace(tools) {
  const list = el("ol", "", "trace");
  for (const tool of tools) {
    const target = tool.args?.post_id ? `(#${tool.args.post_id})` : "";
    const by = tool.by === "model" ? "모델 선택" : "코드 실행";
    const item = el("li", "", `trace-${tool.outcome}`);
    item.append(el("span", `${tool.name}${target}`, "trace-name"), el("span", `${by} · ${OUTCOME_LABELS[tool.outcome]}`, "meta"));
    if (tool.error) {
      item.append(el("span", tool.error, "trace-error"));
    }
    list.append(item);
  }
  return section("사용한 Tool", list);
}

function section(title, ...children) {
  const box = el("div", "", "result-block");
  box.append(el("h2", title, "section-label"), ...children);
  return box;
}

function applyButton(label, onClick) {
  const button = el("button", label, "apply");
  button.type = "button";
  button.addEventListener("click", onClick);
  return button;
}
