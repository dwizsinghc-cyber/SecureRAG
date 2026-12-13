-- The vector extension must already be installed by a database administrator.
CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY CHECK (length(user_id) > 0),
    tenant_id TEXT NOT NULL CHECK (length(tenant_id) > 0),
    username TEXT NOT NULL CHECK (length(username) > 0),
    password_hash TEXT NOT NULL CHECK (length(password_hash) > 0),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (tenant_id, username)
);

CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    text TEXT NOT NULL,
    content_type TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    owner_id TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_segments (
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    segment_index INTEGER NOT NULL CHECK (segment_index >= 0),
    page_number INTEGER CHECK (page_number > 0),
    text TEXT NOT NULL,
    PRIMARY KEY (document_id, segment_index)
);

CREATE TABLE IF NOT EXISTS document_grants (
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    grant_type TEXT NOT NULL CHECK (grant_type IN ('user', 'role')),
    grantee TEXT NOT NULL CHECK (length(grantee) > 0),
    PRIMARY KEY (document_id, grant_type, grantee)
);

CREATE TABLE IF NOT EXISTS chunks (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL CHECK (chunk_index >= 0),
    text TEXT NOT NULL,
    segment_index INTEGER CHECK (segment_index >= 0),
    page_number INTEGER CHECK (page_number > 0),
    embedding vector(768) NOT NULL,
    UNIQUE (document_id, chunk_index),
    FOREIGN KEY (document_id, segment_index)
        REFERENCES document_segments(document_id, segment_index)
);

CREATE INDEX IF NOT EXISTS documents_tenant_idx ON documents (tenant_id);
CREATE INDEX IF NOT EXISTS documents_tenant_hash_idx ON documents (tenant_id, content_hash);
CREATE INDEX IF NOT EXISTS grants_lookup_idx ON document_grants (grant_type, grantee, document_id);
CREATE INDEX IF NOT EXISTS chunks_text_search_idx ON chunks USING GIN (to_tsvector('english', text));
