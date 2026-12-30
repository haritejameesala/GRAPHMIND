CREATE TABLE IF NOT EXISTS graph_extraction_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    extractor_version TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'processing', 'retrying', 'completed', 'dead')),
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    max_attempts INTEGER NOT NULL DEFAULT 5 CHECK (max_attempts BETWEEN 1 AND 20),
    available_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    locked_at TIMESTAMPTZ,
    locked_by TEXT,
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    UNIQUE (document_id, extractor_version)
);

CREATE INDEX IF NOT EXISTS idx_graph_jobs_claim
    ON graph_extraction_jobs (available_at, created_at)
    WHERE status IN ('queued', 'retrying');
CREATE INDEX IF NOT EXISTS idx_graph_jobs_stale
    ON graph_extraction_jobs (locked_at)
    WHERE status = 'processing';
CREATE INDEX IF NOT EXISTS idx_graph_jobs_document
    ON graph_extraction_jobs (document_id, created_at DESC);
