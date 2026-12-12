CREATE TABLE IF NOT EXISTS posts (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    title      TEXT NOT NULL,
    body       TEXT NOT NULL,
    author     TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS comments (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id    INTEGER NOT NULL REFERENCES posts(id),
    author     TEXT NOT NULL,
    body       TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- Tag는 별도 테이블 없이 소문자 문자열로 저장한다 (docs/adr/0002)
CREATE TABLE IF NOT EXISTS post_tags (
    post_id INTEGER NOT NULL REFERENCES posts(id),
    name    TEXT NOT NULL,
    PRIMARY KEY (post_id, name)
);

-- RAG Index. scripts/build_index.py가 전체를 다시 만든다.
-- embedding: 정규화한 768차원 float32 Vector의 bytes (768 x 4 = 3,072 bytes)
-- embed_model, dim: 다른 모델로 만든 Vector가 섞였는지 검색 전에 확인하기 위해 저장한다.
CREATE TABLE IF NOT EXISTS chunks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id     INTEGER NOT NULL REFERENCES posts(id),
    chunk_index INTEGER NOT NULL,
    text        TEXT NOT NULL,
    embedding   BLOB NOT NULL,
    embed_model TEXT NOT NULL,
    dim         INTEGER NOT NULL,
    UNIQUE (post_id, chunk_index)
);
