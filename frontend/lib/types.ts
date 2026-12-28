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
  concepts_indexed: number;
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
}

export interface SearchResponse {
  retrieval: string;
  top_k: number;
  results: SearchResult[];
  note?: string;
  channels?: string[];
  identifiers_detected?: string[];
  matched_concepts?: string[];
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
