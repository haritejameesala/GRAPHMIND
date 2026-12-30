import type { FormEvent } from "react";
import type { AnswerResponse, RetrievalMode, SearchResult } from "../lib/types";
import { ResultCard } from "./shared";

function formatNumber(value: number | null | undefined): string {
  return value == null ? "—" : value.toLocaleString("en-IN");
}

export function ResearchPanel(props: {
  query: string;
  onQueryChange: (value: string) => void;
  mode: RetrievalMode;
  onModeChange: (mode: RetrievalMode) => void;
  onSearch: (event: FormEvent<HTMLFormElement>) => void;
  onGenerateAnswer: () => void;
  busy: boolean;
  error: string;
  searchMeta: string;
  results: SearchResult[];
  answer: AnswerResponse | null;
}) {
  return (
    <section className="page-content">
      <div className="intro-block">
        <div className="section-kicker">RETRIEVAL PLAYGROUND</div>
        <h2>Ask a question across your papers.</h2>
        <p>Run Dense, Hybrid, or graph-assisted retrieval against the same indexed corpus. Generate a cited answer when an LLM provider is configured.</p>
      </div>

      <section className="surface-card query-card">
        <form onSubmit={props.onSearch}>
          <label className="field-label" htmlFor="research-query">RESEARCH QUESTION</label>
          <textarea
            id="research-query"
            value={props.query}
            onChange={(event) => props.onQueryChange(event.target.value)}
            placeholder="e.g. How does QLoRA reduce memory requirements during fine-tuning?"
            rows={3}
            maxLength={2000}
          />
          <div className="query-toolbar">
            <div className="mode-control" role="group" aria-label="Retrieval strategy">
              {(["dense", "hybrid", "graph"] as RetrievalMode[]).map((choice) => (
                <button
                  key={choice}
                  type="button"
                  aria-pressed={props.mode === choice}
                  onClick={() => props.onModeChange(choice)}
                  className={props.mode === choice ? "mode-option selected" : "mode-option"}
                >
                  {choice === "dense" ? "Dense" : choice === "hybrid" ? "Hybrid" : "Graph"}
                </button>
              ))}
            </div>
            <div className="query-actions">
              <button className="secondary-button" type="submit" disabled={props.busy || props.query.trim().length < 3}>
                {props.busy ? "Working…" : "Retrieve passages"}
              </button>
              <button className="primary-button" type="button" onClick={props.onGenerateAnswer} disabled={props.busy || props.query.trim().length < 3}>
                Generate answer <span>→</span>
              </button>
            </div>
          </div>
          <p className="field-hint">
            {props.mode === "graph"
              ? "GraphRAG combines Neo4j vector seeds and bounded claim traversal with PostgreSQL hybrid candidates. New uploads are projected asynchronously."
              : props.mode === "hybrid"
                ? "Hybrid combines dense vectors, PostgreSQL full-text search, and exact technical identifiers with reciprocal-rank fusion."
                : "Dense mode returns the nearest page-aware passages by exact cosine similarity."}
          </p>
        </form>
      </section>

      {props.error ? <div className="notice notice-error">{props.error}</div> : null}

      {props.searchMeta ? (
        <div className="results-heading">
          <div><div className="section-kicker">RETRIEVAL RESULTS</div><h3>{props.results.length} passages returned</h3></div>
          <span className="subtle-tag">{props.searchMeta}</span>
        </div>
      ) : null}

      {props.results.length > 0 ? (
        <div className="result-list">
          {props.results.map((result, index) => (
            <ResultCard key={result.chunk_id} result={result} rank={index + 1} mode={props.mode} />
          ))}
        </div>
      ) : props.searchMeta && !props.answer ? (
        <div className="empty-state"><div className="empty-mark">⌕</div><strong>No passages found</strong><span>Try a more specific term, acronym, or paper title.</span></div>
      ) : null}

      {props.answer ? <AnswerCard answer={props.answer} /> : null}
    </section>
  );
}

function AnswerCard({ answer }: { answer: AnswerResponse }) {
  return (
    <section className="surface-card answer-card">
      <div className="card-heading">
        <div><div className="section-kicker">GENERATED RESPONSE</div><h3>Research answer</h3></div>
        <span className={answer.citation_check.valid ? "status-pill ready" : "status-pill pending"}>
          {answer.citation_check.valid ? "CITATION IDS VALID" : "CHECK CITATIONS"}
        </span>
      </div>
      <p className="answer-text">{answer.answer}</p>
      <div className="answer-meta">
        <span>Retrieval: {answer.retrieval_mode}</span>
        <span>Model: {answer.model || "Not configured"}</span>
        <span>Tokens: {formatNumber(answer.usage.total_tokens)}</span>
        <span>Estimated cost: {answer.estimated_cost_usd == null ? "Unknown" : "$" + answer.estimated_cost_usd.toFixed(5)}</span>
      </div>
      {answer.retrieval_diagnostics ? (
        <div className="graph-result-metrics answer-graph-diagnostics">
          <span><strong>{formatNumber(answer.retrieval_diagnostics.hybrid_candidates)}</strong> hybrid candidates</span>
          <span><strong>{formatNumber(answer.retrieval_diagnostics.graph_candidates)}</strong> graph candidates</span>
          <span><strong>{formatNumber(answer.retrieval_diagnostics.graph_expanded_results)}</strong> graph-expanded passages</span>
          <span><strong>{formatNumber(answer.retrieval_diagnostics.claims_in_context)}</strong> graph claims in context</span>
          <span><strong>{answer.retrieval_diagnostics.max_hops}</strong> claim hops</span>
        </div>
      ) : null}
      <p className="field-hint">
        Citation validation checks marker IDs against retrieved sources. It does not prove that every statement is entailed by the cited passage.
      </p>
      {answer.citation_check.citation_warning ? (
        <div className="notice">{answer.citation_check.citation_warning}</div>
      ) : null}
      <div className="citation-list">
        {answer.citations.map((citation) => (
          <div className="citation-item" key={citation.citation_id}>
            <b>[{citation.citation_id}]</b>
            <span>{citation.title} · PDF page {citation.page_number ?? "—"}</span>
            {citation.source_url ? (
              <a href={citation.source_url} target="_blank" rel="noreferrer">Source ↗</a>
            ) : null}
          </div>
        ))}
      </div>
    </section>
  );
}
