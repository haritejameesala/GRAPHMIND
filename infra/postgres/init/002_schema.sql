CREATE TABLE IF NOT EXISTS documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    arxiv_id TEXT UNIQUE,
    title TEXT NOT NULL,
    authors TEXT[] NOT NULL DEFAULT '{}',
    publication_year SMALLINT,
    source_url TEXT,
    source_sha256 CHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (publication_year IS NULL OR publication_year BETWEEN 1900 AND 2100)
);

CREATE TABLE IF NOT EXISTS chunks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL CHECK (chunk_index >= 0),
    page_number INTEGER CHECK (page_number IS NULL OR page_number > 0),
    content TEXT NOT NULL,
    embedding VECTOR(768),
    embedding_model TEXT NOT NULL DEFAULT 'BAAI/bge-base-en-v1.5',
    embedding_version TEXT NOT NULL DEFAULT 'v1',
    search_vector TSVECTOR GENERATED ALWAYS AS (
        TO_TSVECTOR('simple', COALESCE(content, ''))
    ) STORED,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (document_id, chunk_index)
);

CREATE INDEX IF NOT EXISTS idx_chunks_document_id ON chunks(document_id);
CREATE INDEX IF NOT EXISTS idx_chunks_search_vector ON chunks USING GIN(search_vector);

-- No approximate vector index in the first baseline. Dense retrieval will use
-- exact cosine-distance ordering so the initial benchmark has exact neighbors.
CREATE TABLE IF NOT EXISTS eval_runs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    experiment_name TEXT NOT NULL,
    dataset_version TEXT NOT NULL,
    corpus_version TEXT NOT NULL,
    embedding_model TEXT NOT NULL,
    retrieval_config JSONB NOT NULL DEFAULT '{}'::JSONB,
    recall_at_5 DOUBLE PRECISION,
    mrr DOUBLE PRECISION,
    ndcg_at_5 DOUBLE PRECISION,
    faithfulness DOUBLE PRECISION,
    p95_latency_ms DOUBLE PRECISION,
    cost_per_query_usd DOUBLE PRECISION,
    git_sha TEXT,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_eval_runs_created_at ON eval_runs(created_at DESC);
