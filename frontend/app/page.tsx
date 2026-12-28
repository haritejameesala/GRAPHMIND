"use client";

import { ChangeEvent, FormEvent, useCallback, useEffect, useMemo, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

type Tab = "overview" | "ask" | "corpus" | "graph" | "experiments";
type Mode = "dense" | "hybrid" | "graph";

type DocumentItem = {
  id: string;
  arxiv_id: string | null;
  title: string;
  publication_year: number | null;
  source_url: string | null;
  chunk_count: number;
  pages_with_text: number;
  created_at: string;
};

type SearchResult = {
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
};

type Run = {
  id: string;
  experiment_name: string;
  dataset_version: string;
  embedding_model: string;
  recall_at_5: number | null;
  mrr: number | null;
  ndcg_at_5: number | null;
  p95_latency_ms: number | null;
  created_at: string;
};

type Overview = {
  corpus: { documents: number; chunks: number; pages_with_text: number };
  graph_available: boolean;
  recent_runs: Run[];
  benchmark: { cases_curated: number; target_cases: number; status: string };
};

type GraphStatus = {
  status: string;
  documents_indexed: number;
  chunks_indexed: number;
  concepts_indexed: number;
};

type AnswerPayload = {
  answer: string;
  retrieval_mode: string;
  model: string | null;
  citations: Array<{
    citation_id: string;
    title: string;
    arxiv_id: string | null;
    page_number: number | null;
    source_url: string | null;
  }>;
  citation_check: { valid: boolean; citation_warning: string | null };
  usage: { prompt_tokens: number | null; completion_tokens: number | null; total_tokens: number | null };
  estimated_cost_usd: number | null;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, init);
  if (!response.ok) {
    const raw = await response.text();
    let message = raw || `Request failed (${response.status})`;
    try {
      const parsed = JSON.parse(raw);
      message = parsed.detail || message;
    } catch {
      // Preserve a plain-text API error.
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

function formatNumber(value: number | null | undefined): string {
  return value == null ? "—" : new Intl.NumberFormat("en-IN").format(value);
}

function formatMetric(value: number | null | undefined): string {
  return value == null ? "—" : value.toFixed(3);
}

function shortDate(value: string): string {
  return new Date(value).toLocaleDateString(undefined, {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

const navItems: Array<{ id: Tab; label: string; hint: string; glyph: string }> = [
  { id: "overview", label: "Overview", hint: "Workspace status", glyph: "◫" },
  { id: "ask", label: "Research assistant", hint: "Search and ask", glyph: "⌕" },
  { id: "corpus", label: "Corpus", hint: "Papers and ingestion", glyph: "▤" },
  { id: "graph", label: "Knowledge graph", hint: "Concept connections", glyph: "⌘" },
  { id: "experiments", label: "Experiments", hint: "Evaluation history", glyph: "⌁" },
];

export default function Home() {
  const [tab, setTab] = useState<Tab>("overview");
  const [overview, setOverview] = useState<Overview | null>(null);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [graphStatus, setGraphStatus] = useState<GraphStatus | null>(null);
  const [apiError, setApiError] = useState("");
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<Mode>("hybrid");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [answer, setAnswer] = useState<AnswerPayload | null>(null);
  const [busy, setBusy] = useState(false);
  const [searchError, setSearchError] = useState("");
  const [searchMeta, setSearchMeta] = useState("");
  const [paperTitle, setPaperTitle] = useState("");
  const [arxivId, setArxivId] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadMessage, setUploadMessage] = useState("");
  const [graphBusy, setGraphBusy] = useState(false);
  const [graphMessage, setGraphMessage] = useState("");
  const [filter, setFilter] = useState("");

  const refreshWorkspace = useCallback(async () => {
    setApiError("");
    const [overviewResult, documentsResult, graphResult] = await Promise.allSettled([
      request<Overview>("/v1/metrics/overview"),
      request<{ documents: DocumentItem[] }>("/v1/documents?limit=250"),
      request<GraphStatus>("/v1/graph/status"),
    ]);

    if (overviewResult.status === "fulfilled") setOverview(overviewResult.value);
    else setApiError(overviewResult.reason instanceof Error ? overviewResult.reason.message : "Could not load API overview.");

    if (documentsResult.status === "fulfilled") setDocuments(documentsResult.value.documents);
    if (graphResult.status === "fulfilled") setGraphStatus(graphResult.value);
    else setGraphStatus(null);
  }, []);

  useEffect(() => {
    void refreshWorkspace();
  }, [refreshWorkspace]);

  const filteredDocuments = useMemo(() => {
    const term = filter.trim().toLowerCase();
    if (!term) return documents;
    return documents.filter((paper) =>
      [paper.title, paper.arxiv_id || ""].some((field) => field.toLowerCase().includes(term)),
    );
  }, [documents, filter]);

  async function runSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!query.trim()) return;
    setBusy(true);
    setSearchError("");
    setSearchMeta("");
    setResults([]);
    setAnswer(null);
    try {
      const path = mode === "graph" ? "/v1/search/graph" : `/v1/search/${mode}`;
      const payload = mode === "graph"
        ? { query: query.trim(), top_k: 5 }
        : { query: query.trim(), top_k: 5, candidate_k: 20, rrf_k: 60 };
      const data = await request<{ results: SearchResult[]; retrieval?: string; note?: string }>(
        path,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        },
      );
      setResults(data.results || []);
      setSearchMeta(data.note || data.retrieval || mode);
    } catch (error) {
      setSearchError(error instanceof Error ? error.message : "Search failed.");
    } finally {
      setBusy(false);
    }
  }

  async function generateAnswer() {
    if (!query.trim()) return;
    setBusy(true);
    setSearchError("");
    setResults([]);
    setAnswer(null);
    try {
      const data = await request<AnswerPayload>("/v1/answers", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: query.trim(),
          retrieval_mode: mode,
          top_k: 5,
          candidate_k: 20,
        }),
      });
      setAnswer(data);
    } catch (error) {
      setSearchError(error instanceof Error ? error.message : "Answer generation failed.");
    } finally {
      setBusy(false);
    }
  }

  async function uploadPaper(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedFile || paperTitle.trim().length < 2) {
      setUploadMessage("Choose a PDF and enter its paper title.");
      return;
    }
    const body = new FormData();
    body.append("file", selectedFile);
    body.append("title", paperTitle.trim());
    if (arxivId.trim()) body.append("arxiv_id", arxivId.trim());

    setUploading(true);
    setUploadMessage("");
    try {
      const result = await request<{ duplicate: boolean; chunks_created: number; pages_extracted?: number }>(
        "/v1/documents/upload",
        { method: "POST", body },
      );
      setUploadMessage(
        result.duplicate
          ? "This PDF is already in the corpus."
          : `Indexed ${result.pages_extracted} pages into ${result.chunks_created} chunks.`,
      );
      setPaperTitle("");
      setArxivId("");
      setSelectedFile(null);
      const input = document.getElementById("paper-file") as HTMLInputElement | null;
      if (input) input.value = "";
      await refreshWorkspace();
    } catch (error) {
      setUploadMessage(error instanceof Error ? error.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function rebuildGraph() {
    setGraphBusy(true);
    setGraphMessage("");
    try {
      const result = await request<{
        documents_indexed: number;
        chunks_indexed: number;
        concepts_indexed: number;
      }>("/v1/graph/reindex", { method: "POST" });
      setGraphMessage(
        `Indexed ${result.documents_indexed} papers, ${result.chunks_indexed} chunks and ${result.concepts_indexed} concepts.`,
      );
      await refreshWorkspace();
    } catch (error) {
      setGraphMessage(error instanceof Error ? error.message : "Graph indexing failed.");
    } finally {
      setGraphBusy(false);
    }
  }

  function onFileChange(event: ChangeEvent<HTMLInputElement>) {
    setSelectedFile(event.target.files?.[0] || null);
    setUploadMessage("");
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">G</div>
          <div>
            <div className="brand-name">GraphMind</div>
            <div className="brand-caption">RESEARCH INTELLIGENCE</div>
          </div>
        </div>

        <div className="workspace-label">WORKSPACE</div>
        <nav className="nav-list" aria-label="Main navigation">
          {navItems.map((item) => (
            <button
              key={item.id}
              className={`nav-item ${tab === item.id ? "active" : ""}`}
              onClick={() => setTab(item.id)}
              type="button"
            >
              <span className="nav-glyph">{item.glyph}</span>
              <span className="nav-copy">
                <strong>{item.label}</strong>
                <small>{item.hint}</small>
              </span>
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="connection-row">
            <span className={overview ? "pulse-dot online" : "pulse-dot"} />
            <span>{overview ? "API connected" : "Checking API"}</span>
          </div>
          <div className="sidebar-footnote">Local-first research workspace</div>
          <a className="docs-link" href={`${API_BASE}/docs`} target="_blank" rel="noreferrer">
            API documentation <span>↗</span>
          </a>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div>
            <div className="breadcrumb">GraphMind <span>/</span> {navItems.find((item) => item.id === tab)?.label}</div>
            <h1>{tab === "overview" ? "Research workspace" : navItems.find((item) => item.id === tab)?.label}</h1>
          </div>
          <div className="topbar-actions">
            <div className="environment-tag"><span /> LOCAL ENVIRONMENT</div>
            <button className="icon-button" type="button" onClick={() => void refreshWorkspace()} aria-label="Refresh workspace">↻</button>
          </div>
        </header>

        {apiError && (
          <div className="notice notice-error">
            <strong>Backend connection issue</strong>
            <span>{apiError}. Start the API and check {API_BASE}.</span>
          </div>
        )}

        {tab === "overview" && (
          <section className="page-content">
            <div className="welcome-row">
              <div>
                <div className="section-kicker">YOUR RESEARCH CORPUS</div>
                <h2>Evidence before answers.</h2>
                <p>Explore indexed papers, retrieve passages, and compare retrieval strategies against a curated benchmark.</p>
              </div>
              <button className="primary-button" onClick={() => setTab("ask")} type="button">Ask your corpus <span>→</span></button>
            </div>

            <div className="stat-grid">
              <StatCard label="Indexed papers" value={formatNumber(overview?.corpus.documents)} detail="PDF documents in PostgreSQL" />
              <StatCard label="Text chunks" value={formatNumber(overview?.corpus.chunks)} detail="Page-aware passages with vectors" />
              <StatCard label="Pages with text" value={formatNumber(overview?.corpus.pages_with_text)} detail="Distinct paper-page pairs" />
              <StatCard label="Evaluation cases" value={`${formatNumber(overview?.benchmark.cases_curated)} / ${formatNumber(overview?.benchmark.target_cases)}`} detail="Source-grounded golden set" />
            </div>

            <div className="content-grid">
              <section className="surface-card">
                <div className="card-heading">
                  <div><div className="section-kicker">RETRIEVAL PIPELINE</div><h3>Available strategies</h3></div>
                  <span className="subtle-tag">3 modes</span>
                </div>
                <div className="strategy-row">
                  <div className="strategy-index">01</div>
                  <div className="strategy-copy"><strong>Dense retrieval</strong><span>Local BGE embeddings with exact pgvector cosine search.</span></div>
                  <span className="status-pill ready">READY</span>
                </div>
                <div className="strategy-row">
                  <div className="strategy-index">02</div>
                  <div className="strategy-copy"><strong>Hybrid retrieval</strong><span>Dense + PostgreSQL full-text + title-aware identifiers with RRF.</span></div>
                  <span className="status-pill ready">READY</span>
                </div>
                <div className="strategy-row">
                  <div className="strategy-index">03</div>
                  <div className="strategy-copy"><strong>Graph-assisted retrieval</strong><span>Neo4j concept co-occurrence graph, built from indexed passages.</span></div>
                  <span className={`status-pill ${graphStatus?.status === "ready" ? "ready" : "pending"}`}>{graphStatus?.status === "ready" ? "CONNECTED" : "NOT INDEXED"}</span>
                </div>
                <p className="method-note">Graph mode is a deterministic lexical entity graph baseline, not an LLM-extracted ontology.</p>
              </section>

              <section className="surface-card">
                <div className="card-heading">
                  <div><div className="section-kicker">BENCHMARK READINESS</div><h3>Evaluation status</h3></div>
                  <span className="status-pill pending">IN CURATION</span>
                </div>
                <div className="benchmark-number">{formatNumber(overview?.benchmark.cases_curated)}<span> / 30</span></div>
                <div className="progress-track"><div className="progress-fill" style={{ width: `${Math.min(100, ((overview?.benchmark.cases_curated || 0) / 30) * 100)}%` }} /></div>
                <div className="benchmark-breakdown">
                  <span>10 single-hop</span><span>15 multi-hop</span><span>5 unanswerable</span>
                </div>
                <p className="method-note">The benchmark stays empty until every answer and page quote is checked against the source PDF.</p>
              </section>
            </div>

            <section className="surface-card recent-card">
              <div className="card-heading">
                <div><div className="section-kicker">CORPUS</div><h3>Recently indexed papers</h3></div>
                <button className="text-button" onClick={() => setTab("corpus")} type="button">View corpus <span>→</span></button>
              </div>
              <DocumentTable documents={documents.slice(0, 5)} compact />
            </section>
          </section>
        )}

        {tab === "ask" && (
          <section className="page-content">
            <div className="intro-block">
              <div className="section-kicker">RETRIEVAL PLAYGROUND</div>
              <h2>Ask a question across your papers.</h2>
              <p>Run retrieval on the same corpus using Dense, Hybrid, or graph-assisted search. Generate a cited answer when an LLM provider is configured.</p>
            </div>
            <section className="surface-card query-card">
              <form onSubmit={runSearch}>
                <label className="field-label" htmlFor="research-query">RESEARCH QUESTION</label>
                <textarea id="research-query" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="e.g. How does QLoRA reduce memory requirements during fine-tuning?" rows={3} />
                <div className="query-toolbar">
                  <div className="mode-control" role="group" aria-label="Retrieval strategy">
                    {(["dense", "hybrid", "graph"] as Mode[]).map((choice) => (
                      <button key={choice} type="button" onClick={() => setMode(choice)} className={mode === choice ? "mode-option selected" : "mode-option"}>{choice === "dense" ? "Dense" : choice === "hybrid" ? "Hybrid" : "Graph"}</button>
                    ))}
                  </div>
                  <div className="query-actions">
                    <button className="secondary-button" type="submit" disabled={busy || !query.trim()}>{busy ? "Working…" : "Retrieve passages"}</button>
                    <button className="primary-button" type="button" onClick={() => void generateAnswer()} disabled={busy || !query.trim()}>Generate answer <span>→</span></button>
                  </div>
                </div>
                {mode === "graph" && <p className="field-hint">Graph mode requires a Neo4j index. Open Knowledge graph and run the index once after starting the graph service.</p>}
              </form>
            </section>

            {searchError && <div className="notice notice-error">{searchError}</div>}
            {searchMeta && <div className="results-heading"><div><div className="section-kicker">RETRIEVAL RESULTS</div><h3>{results.length} passages returned</h3></div><span className="subtle-tag">{searchMeta}</span></div>}
            {answer && (
              <section className="surface-card answer-card">
                <div className="card-heading">
                  <div><div className="section-kicker">GENERATED RESPONSE</div><h3>Research answer</h3></div>
                  <span className={answer.citation_check.valid ? "status-pill ready" : "status-pill pending"}>{answer.citation_check.valid ? "CITATIONS PRESENT" : "CHECK CITATIONS"}</span>
                </div>
                <p className="answer-text">{answer.answer}</p>
                <div className="answer-meta">
                  <span>Model: {answer.model || "Not configured"}</span>
                  <span>Tokens: {formatNumber(answer.usage.total_tokens)}</span>
                  <span>Estimated cost: {answer.estimated_cost_usd == null ? "Unknown" : `$${answer.estimated_cost_usd.toFixed(5)}`}</span>
                </div>
                {answer.citation_check.citation_warning && <p className="field-hint">{answer.citation_check.citation_warning}</p>}
                <div className="citation-list">
                  {answer.citations.map((citation) => (
                    <div className="citation-item" key={citation.citation_id}>
                      <b>[{citation.citation_id}]</b>
                      <span>{citation.title} · PDF page {citation.page_number ?? "—"}</span>
                      {citation.source_url && <a href={citation.source_url} target="_blank" rel="noreferrer">Source ↗</a>}
                    </div>
                  ))}
                </div>
              </section>
            )}

            {results.length > 0 && (
              <div className="result-list">
                {results.map((result, index) => <ResultCard key={result.chunk_id} result={result} rank={index + 1} mode={mode} />)}
              </div>
            )}
            {!results.length && !answer && !busy && !searchError && (
              <div className="empty-state"><div className="empty-mark">⌕</div><strong>Results will appear here</strong><span>Enter a question and choose a retrieval strategy to inspect the evidence.</span></div>
            )}
          </section>
        )}

        {tab === "corpus" && (
          <section className="page-content">
            <div className="intro-row">
              <div className="intro-block"><div className="section-kicker">DOCUMENT LIBRARY</div><h2>Research corpus</h2><p>Manage the source papers used by GraphMind retrieval.</p></div>
              <span className="subtle-tag">{documents.length} indexed papers</span>
            </div>

            <section className="surface-card upload-card">
              <div className="card-heading"><div><div className="section-kicker">ADD TO CORPUS</div><h3>Upload a research paper</h3></div><span className="subtle-tag">PDF · 50 MiB max</span></div>
              <form className="upload-form" onSubmit={uploadPaper}>
                <label className="upload-drop" htmlFor="paper-file">
                  <span className="upload-icon">↑</span>
                  <strong>{selectedFile ? selectedFile.name : "Choose a PDF file"}</strong>
                  <small>Text-based PDFs up to 50 MiB. Scanned PDFs require OCR and are not supported.</small>
                  <input id="paper-file" type="file" accept="application/pdf,.pdf" onChange={onFileChange} />
                </label>
                <div className="upload-fields">
                  <label>Paper title<input value={paperTitle} onChange={(event) => setPaperTitle(event.target.value)} placeholder="Title as printed in the paper" /></label>
                  <label>arXiv ID <span className="optional-label">OPTIONAL</span><input value={arxivId} onChange={(event) => setArxivId(event.target.value)} placeholder="e.g. 2305.14314" /></label>
                  <button className="primary-button" type="submit" disabled={uploading || !selectedFile}>{uploading ? "Ingesting…" : "Upload and index"} <span>→</span></button>
                </div>
              </form>
              {uploadMessage && <div className="notice">{uploadMessage}</div>}
            </section>

            <section className="surface-card">
              <div className="card-heading">
                <div><div className="section-kicker">INDEXED SOURCES</div><h3>All papers</h3></div>
                <input className="search-filter" value={filter} onChange={(event) => setFilter(event.target.value)} placeholder="Filter by title or arXiv ID" aria-label="Filter papers" />
              </div>
              <DocumentTable documents={filteredDocuments} />
            </section>
          </section>
        )}

        {tab === "graph" && (
          <section className="page-content">
            <div className="intro-block">
              <div className="section-kicker">NEO4J · GRAPH INDEX</div>
              <h2>Connect concepts across papers.</h2>
              <p>Build a lexical entity co-occurrence graph from the existing PostgreSQL chunks, then use matched concepts and neighboring chunks for graph-assisted retrieval.</p>
            </div>
            <div className="stat-grid graph-stats">
              <StatCard label="Graph papers" value={formatNumber(graphStatus?.documents_indexed)} detail="Document nodes indexed" />
              <StatCard label="Graph chunks" value={formatNumber(graphStatus?.chunks_indexed)} detail="Passage nodes indexed" />
              <StatCard label="Concept nodes" value={formatNumber(graphStatus?.concepts_indexed)} detail="Title terms and technical tokens" />
              <StatCard label="Graph service" value={graphStatus ? "Connected" : "Offline"} detail="Neo4j connection status" />
            </div>
            <section className="surface-card graph-action-card">
              <div className="graph-icon">⌘</div>
              <div className="graph-action-copy"><h3>Build or refresh the graph index</h3><p>Reindexing reads the current PostgreSQL corpus and replaces only GraphMind-labelled nodes in Neo4j. It does not delete relational documents or vectors.</p></div>
              <button className="primary-button" onClick={() => void rebuildGraph()} disabled={graphBusy || !overview?.graph_available}>{graphBusy ? "Building graph…" : "Rebuild graph index"} <span>→</span></button>
            </section>
            {graphMessage && <div className="notice">{graphMessage}</div>}
            <section className="surface-card">
              <div className="card-heading"><div><div className="section-kicker">GRAPH MODEL</div><h3>Node and relationship design</h3></div><span className="subtle-tag">Deterministic extraction</span></div>
              <div className="graph-schema">
                <div className="schema-node document-node"><strong>ResearchPaper</strong><small>arXiv ID · title</small></div>
                <div className="schema-edge"><span>HAS_CHUNK</span><i /></div>
                <div className="schema-node chunk-node"><strong>Chunk</strong><small>page · passage text</small></div>
                <div className="schema-edge"><span>MENTIONS</span><i /></div>
                <div className="schema-node concept-node"><strong>Concept</strong><small>normalized term</small></div>
              </div>
              <p className="method-note">Concept extraction uses title terms and acronym/model-token patterns. Relationships are lexical co-occurrences; semantic correctness is not assumed.</p>
            </section>
          </section>
        )}

        {tab === "experiments" && (
          <section className="page-content">
            <div className="intro-block"><div className="section-kicker">MEASUREMENT HISTORY</div><h2>Retrieval experiments</h2><p>Persisted runs from the golden evaluation harness. No scores are fabricated when the dataset is empty.</p></div>
            <section className="surface-card">
              <div className="card-heading"><div><div className="section-kicker">RECENT RUNS</div><h3>Evaluation history</h3></div><span className="subtle-tag">{overview?.recent_runs.length || 0} runs</span></div>
              {overview?.recent_runs.length ? (
                <div className="table-wrap"><table><thead><tr><th>Experiment</th><th>Dataset</th><th>Recall@5</th><th>MRR</th><th>nDCG@5</th><th>P95 ms</th><th>Date</th></tr></thead>
                  <tbody>{overview.recent_runs.map((run) => <tr key={run.id}><td><strong>{run.experiment_name}</strong><small>{run.embedding_model}</small></td><td>{run.dataset_version}</td><td>{formatMetric(run.recall_at_5)}</td><td>{formatMetric(run.mrr)}</td><td>{formatMetric(run.ndcg_at_5)}</td><td>{formatNumber(run.p95_latency_ms)}</td><td>{shortDate(run.created_at)}</td></tr>)}</tbody>
                </table></div>
              ) : (
                <div className="empty-state compact-empty"><div className="empty-mark">⌁</div><strong>No experiment runs yet</strong><span>Curate and validate the golden set before comparing retrieval quality.</span></div>
              )}
            </section>
            <section className="surface-card benchmark-callout">
              <div><div className="section-kicker">GOLDEN DATASET</div><h3>30 source-grounded cases are the target</h3><p>10 single-hop, 15 multi-hop and 5 unanswerable questions. Every answerable case needs a verified quote and PDF page reference.</p></div>
              <div className="benchmark-state"><strong>{formatNumber(overview?.benchmark.cases_curated)} / 30</strong><span>curated cases</span></div>
            </section>
          </section>
        )}

        <footer className="page-footer"><span>GraphMind · Evaluation-driven research retrieval</span><span>Local API · {API_BASE}</span></footer>
      </main>
    </div>
  );
}

function StatCard({ label, value, detail }: { label: string; value: string; detail: string }) {
  return <article className="stat-card"><span>{label}</span><strong>{value}</strong><small>{detail}</small></article>;
}

function DocumentTable({ documents, compact = false }: { documents: DocumentItem[]; compact?: boolean }) {
  if (!documents.length) return <div className="empty-inline">No indexed papers match this view.</div>;
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th>Paper</th><th>arXiv ID</th><th>Pages</th><th>Chunks</th>{!compact && <th>Source</th>}</tr></thead>
        <tbody>
          {documents.map((paper) => (
            <tr key={paper.id}>
              <td><strong>{paper.title}</strong>{paper.publication_year && <small>{paper.publication_year}</small>}</td>
              <td>{paper.arxiv_id || "—"}</td>
              <td>{formatNumber(paper.pages_with_text)}</td>
              <td>{formatNumber(paper.chunk_count)}</td>
              {!compact && <td>{paper.source_url ? <a className="source-link" href={paper.source_url} target="_blank" rel="noreferrer">Open ↗</a> : "—"}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ResultCard({ result, rank, mode }: { result: SearchResult; rank: number; mode: Mode }) {
  return (
    <article className="result-card">
      <div className="result-topline"><span className="rank-label">RANK {String(rank).padStart(2, "0")}</span><span>{result.arxiv_id || "Unknown source"} · PDF page {result.page_number ?? "—"}</span></div>
      <h3>{result.title}</h3>
      <p>{result.content}</p>
      <div className="result-bottom">
        <span>{mode === "dense" && result.similarity != null ? `Cosine ${result.similarity.toFixed(4)}` : mode === "hybrid" && result.rrf_score != null ? `RRF ${result.rrf_score.toFixed(5)}` : mode === "graph" && result.graph_score != null ? `Graph score ${result.graph_score}` : "Retrieved evidence"}</span>
        {result.retrieval_ranks && <span>Channels: {Object.entries(result.retrieval_ranks).map(([name, value]) => `${name} #${value}`).join(" · ")}</span>}
        {result.source_url && <a href={result.source_url} target="_blank" rel="noreferrer">Open paper ↗</a>}
      </div>
      {result.matched_concepts?.length ? <div className="concept-tags">{result.matched_concepts.map((concept) => <span key={concept}>{concept}</span>)}</div> : null}
    </article>
  );
}
