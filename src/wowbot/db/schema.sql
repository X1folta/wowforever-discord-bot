CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE IF NOT EXISTS entities (
    kind          text NOT NULL,
    id            bigint NOT NULL,
    name_en       text NOT NULL,
    name_de       text,
    data          jsonb NOT NULL,
    mixed_de      boolean NOT NULL,
    content_hash  text NOT NULL,
    source_commit text NOT NULL,
    updated_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (kind, id)
);
CREATE INDEX IF NOT EXISTS entities_name_en_trgm ON entities USING gin (name_en gin_trgm_ops);
CREATE INDEX IF NOT EXISTS entities_name_de_trgm ON entities USING gin (name_de gin_trgm_ops);

-- Ein Chunk pro Entität und Sprache. 'simple' stemmt nicht, passt also für DE und EN.
CREATE TABLE IF NOT EXISTS chunks (
    kind      text NOT NULL,
    entity_id bigint NOT NULL,
    lang      text NOT NULL,
    content   text NOT NULL,
    embedding vector(1024) NOT NULL,
    fts       tsvector GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED,
    PRIMARY KEY (kind, entity_id, lang),
    FOREIGN KEY (kind, entity_id) REFERENCES entities (kind, id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS chunks_embedding ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS chunks_fts ON chunks USING gin (fts);

CREATE TABLE IF NOT EXISTS answers (
    message_id    bigint PRIMARY KEY,
    channel_id    bigint NOT NULL,
    user_id       bigint NOT NULL,
    question      text NOT NULL,
    answer        text NOT NULL,
    lang          text NOT NULL,
    sources       jsonb NOT NULL,
    input_tokens  integer NOT NULL,
    output_tokens integer NOT NULL,
    latency_ms    integer NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS feedback (
    message_id bigint NOT NULL REFERENCES answers (message_id) ON DELETE CASCADE,
    user_id    bigint NOT NULL,
    value      smallint NOT NULL CHECK (value IN (-1, 1)),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (message_id, user_id)
);
