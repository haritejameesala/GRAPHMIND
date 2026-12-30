export type WorkspaceTab = "overview" | "ask" | "corpus" | "graph" | "experiments";
export type RetrievalMode = "dense" | "hybrid" | "graph";

export interface DocumentRecord {
  id: string;
  arxiv_id: string | null;
  title: string;
  publication_year: number | null;
  source_url: string | null;
  chunk_count: number;
  pages_with_text: number;
  created_at: string;
}

export interface EvaluationRun {
  id: string;
  experiment_name: string;
  dataset_version: string;
  embedding_model: string;
  recall_at_5: number | null;
  mrr: number | null;
  ndcg_at_5: number | null;
  p95_latency_ms: number | null;
  created_at: string;
}

export interface WorkspaceOverview {
  corpus: {
    documents: number;
    chunks: number;
    pages_with_text: number;
  };
  graph_available: boolean;
  recent_runs: EvaluationRun[];
  benchmark: {
    cases_curated: number;
    target_cases: number;
    status: string;
  };
}

export interface GraphIndexStatus {
  status: string;
  documents_indexed: number;
  chunks_indexed: number;
  entities_indexed: number;
  claims_indexed: number;
  vector_index_state: string;
  fulltext_index_state: string;
  jobs: {
    queued: number;
    processing: number;
    retrying: number;
    completed: number;
    dead: number;
  };
  worker_running: boolean;
}

export interface GraphEntity {
  entity_id: string;
  name: string;
  entity_type: string;
  relationship_count: number;
  evidence_chunks: number;
}

export interface GraphEntityRelationship {
  subject: string;
  predicate: string;
  object: string;
  confidence: number;
  polarity: string;
  evidence_quote: string;
  sources: Array<{
    title: string | null;
    page_number: number | null;
    chunk_id: string | null;
    document_id: string | null;
  }>;
}

export interface GraphEntityDetail {
  entity_id: string;
  name: string;
  entity_type: string;
  relationships: GraphEntityRelationship[];
}

export interface GraphReindexResponse {
  status: string;
  documents_considered: number;
  message: string;
  jobs: GraphIndexStatus["jobs"];
}

export interface SearchResult {
  chunk_id: string;
  document_id: string;
  arxiv_id: string | null;
  title: string;
  source_url: string | null;
  page_number: number | null;
  content: string;
  similarity?: number;
  rrf_score?: number;
  graph_score?: number;
  retrieval_ranks?: Record<string, number>;
  matched_concepts?: string[];
  related_concepts?: string[];
  graph_claims?: Array<{
    subject: string;
    predicate: string;
    object: string;
    evidence_quote: string;
    confidence: number;
    polarity: string;
    source_title: string | null;
    source_page: number | null;
    source_chunk_id: string | null;
    source_document_id: string | null;
    source_url: string | null;
    source_arxiv_id: string | null;
  }>;
  seed_entities?: string[];
  connected_entities?: string[];
}

export interface SearchResponse {
  retrieval: string;
  top_k: number;
  results: SearchResult[];
  note?: string;
  channels?: string[];
  identifiers_detected?: string[];
  matched_concepts?: string[];
  hybrid_candidates?: number;
  graph_candidates?: number;
  graph_expanded_results?: number;
  claims_in_results?: number;
  max_hops?: number;
}

export interface Citation {
  citation_id: string;
  chunk_id?: string;
  document_id?: string;
  title: string;
  arxiv_id: string | null;
  page_number: number | null;
  source_url: string | null;
}

export interface AnswerResponse {
  answer: string;
  retrieval_mode: RetrievalMode;
  model: string | null;
  citations: Citation[];
  evaluation_contexts?: string[];
  citation_check: {
    valid: boolean;
    valid_citations?: string[];
    unknown_citations?: string[];
    has_citation?: boolean;
    citation_warning: string | null;
  };
  usage: {
    prompt_tokens: number | null;
    completion_tokens: number | null;
    total_tokens: number | null;
  };
  estimated_cost_usd: number | null;
  retrieval_diagnostics?: {
    hybrid_candidates: number;
    graph_candidates: number;
    graph_expanded_results: number;
    claims_in_context: number;
    max_hops: number;
  };
}

export interface LivenessResponse {
  status: string;
}

export interface ReadinessResponse {
  status: string;
  database: string;
}

export interface ServiceHealth {
  live: "checking" | "online" | "offline";
  database: "checking" | "ready" | "unavailable";
  message: string | null;
}
