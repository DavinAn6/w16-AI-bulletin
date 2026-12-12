-- 게시글
CREATE TABLE IF NOT EXISTS posts (
  id         TEXT PRIMARY KEY,
  title      TEXT NOT NULL,
  body       TEXT NOT NULL,
  author     TEXT NOT NULL,
  tags       TEXT NOT NULL DEFAULT '[]',   -- JSON 배열
  created_at TEXT NOT NULL                 -- ISO 8601
);

-- 댓글
CREATE TABLE IF NOT EXISTS comments (
  id         TEXT PRIMARY KEY,
  post_id    TEXT NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
  author     TEXT NOT NULL,
  body       TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_comments_post ON comments(post_id);

-- RAG 청크 (임베딩은 JSON 문자열로 저장)
CREATE TABLE IF NOT EXISTS chunks (
  id          TEXT PRIMARY KEY,
  post_id     TEXT NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
  chunk_index INTEGER NOT NULL,
  text        TEXT NOT NULL,
  embedding   TEXT,
  model       TEXT,
  created_at  TEXT NOT NULL,
  source_type TEXT NOT NULL DEFAULT 'post',   -- 'post' | 'comment'
  comment_id  TEXT
);

CREATE INDEX IF NOT EXISTS idx_chunks_post ON chunks(post_id);

-- AI가 글을 분석해 뽑은 파생 태그. 화면에는 표시하지 않고 검색에만 쓴다.
CREATE TABLE IF NOT EXISTS post_ai_tags (
  post_id    TEXT NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
  tag        TEXT NOT NULL,
  model      TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (post_id, tag)
);

CREATE INDEX IF NOT EXISTS idx_post_ai_tags_tag ON post_ai_tags(tag);
