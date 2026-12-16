"""Tool 결과에서 Agent 응답 근거를 모은다.

RAG 답변과 같은 모양(`sources`, `related`, `cases`, `max_score`)으로
일반 Agent 결과를 채운다. 원문 전체는 담지 않고 120자 snippet만 쓴다.
"""


class Evidence:
    def __init__(self):
        self.sources = []
        self.related = []
        self.cases = []
        self.max_score = 0.0
        self.report = None
        self._source_keys = set()
        self._related_keys = set()

    @property
    def has_evidence(self):
        return bool(self.sources or self.related or self.report)

    def add(self, name, arguments, result):
        if not isinstance(result, dict):
            return

        if name == "search_posts":
            self._add_search(result)
        elif name == "get_post":
            self._add_post(result.get("post") or {})
        elif name == "summarize_thread":
            self._add_summary(result)
        elif name in {"weekly_report", "compose_draft"}:
            # 검색 근거는 없지만 성공한 작업 결과(통계/초안)도 답변 가능 상태로 둔다.
            self.report = result

    def _add_search(self, result):
        for item in result.get("results") or []:
            if not isinstance(item, dict):
                continue
            source = self._candidate(item)
            self._append_source(source)
            self._append_related(source)

    def _add_post(self, post):
        if not isinstance(post, dict):
            return
        source = {
            "post_id": post.get("id"),
            "title": post.get("title", ""),
            "score": 0.0,
            "source_type": "post",
            "snippet": (post.get("body") or "")[:120],
            "comment_count": len(post.get("comments") or []),
        }
        self._append_source(source)
        self._append_related(source)

    def _add_summary(self, result):
        source = {
            "post_id": result.get("post_id"),
            "title": result.get("title", ""),
            "score": 0.0,
            "source_type": "post",
            "snippet": (result.get("summary") or "")[:120],
        }
        self._append_source(source)
        self._append_related(source)

    def _candidate(self, item):
        score = self._score(item.get("score"))
        return {
            "post_id": item.get("post_id"),
            "title": item.get("title", ""),
            "score": score,
            "source_type": item.get("source_type", "post"),
            "snippet": (item.get("snippet") or item.get("text") or "")[:120],
            "comment_count": item.get("comment_count") or 0,
        }

    def _score(self, value):
        try:
            score = round(float(value), 4)
        except (TypeError, ValueError):
            score = 0.0
        self.max_score = max(self.max_score, score)
        return score

    def _append_source(self, source):
        key = source.get("post_id") or source.get("title")
        if key in self._source_keys:
            return
        self._source_keys.add(key)
        self.sources.append(source)

    def _append_related(self, source):
        key = source.get("post_id") or source.get("title")
        if key in self._related_keys:
            return
        self._related_keys.add(key)
        self.related.append(source)
