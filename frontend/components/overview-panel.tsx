import type { DocumentRecord, GraphIndexStatus, WorkspaceOverview } from "../lib/types";
import { DocumentTable, StatCard } from "./shared";

function formatNumber(value: number | null | undefined): string {
  return value == null ? "—" : value.toLocaleString("en-IN");
}

export function OverviewPanel(props: {
  overview: WorkspaceOverview | null;
  documents: DocumentRecord[];
  graphStatus: GraphIndexStatus | null;
  onAsk: () => void;
  onOpenCorpus: () => void;
}) {
  const { overview, documents, graphStatus } = props;
  const benchmark = overview?.benchmark;
  const curated = benchmark?.cases_curated ?? 0;
  const target = benchmark?.target_cases ?? 30;
  const graphConnected = overview?.graph_available === true && graphStatus?.status === "ready";

  return (
    <section className="page-content">
      <div className="welcome-row">
        <div>
          <div className="section-kicker">YOUR RESEARCH CORPUS</div>
          <h2>Evidence before answers.</h2>
          <p>Explore indexed papers, retrieve passages, and compare retrieval strategies against a source-checked benchmark.</p>
        </div>
        <button className="primary-button" onClick={props.onAsk} type="button">
          Ask your corpus <span>→</span>
        </button>
      </div>

      <div className="stat-grid">
        <StatCard label="Indexed papers" value={formatNumber(overview?.corpus.documents)} detail="PDF documents in PostgreSQL" />
        <StatCard label="Text chunks" value={formatNumber(overview?.corpus.chunks)} detail="Page-aware passages with vectors" />
        <StatCard label="Pages with text" value={formatNumber(overview?.corpus.pages_with_text)} detail="Distinct paper-page pairs" />
        <StatCard label="Evaluation cases" value={formatNumber(curated) + " / " + formatNumber(target)} detail="Verified golden-set cases" />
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
            <div className="strategy-copy"><strong>Hybrid retrieval</strong><span>Dense + PostgreSQL full-text + identifier channels fused with RRF.</span></div>
            <span className="status-pill ready">READY</span>
          </div>
          <div className="strategy-row">
            <div className="strategy-index">03</div>
            <div className="strategy-copy"><strong>GraphRAG retrieval</strong><span>Neo4j vector seeds, provenance-backed claims, bounded multi-hop Cypher and hybrid RRF.</span></div>
            <span className={"status-pill " + (graphConnected ? "ready" : "pending")}>
              {graphConnected ? "READY" : graphStatus?.status === "indexing" ? "INDEXING" : "OFFLINE"}
            </span>
          </div>
          <p className="method-note">Graph extraction is asynchronous. Claims are persisted only when their supporting quotation is verified against the original page-aware chunk.</p>
        </section>

        <section className="surface-card">
          <div className="card-heading">
            <div><div className="section-kicker">BENCHMARK READINESS</div><h3>Evaluation status</h3></div>
            <span className="status-pill pending">SOURCE CURATION</span>
          </div>
          <div className="benchmark-number">{formatNumber(curated)}<span> / {formatNumber(target)}</span></div>
          <div className="progress-track">
            <div className="progress-fill" style={{ width: Math.min(100, target ? (curated / target) * 100 : 0) + "%" }} />
          </div>
          <div className="benchmark-breakdown">
            <span>10 single-hop</span><span>15 multi-hop</span><span>5 unanswerable</span>
          </div>
          <p className="method-note">The golden set remains empty until expected answers and supporting page quotes are verified against the actual PDFs.</p>
        </section>
      </div>

      <section className="surface-card recent-card">
        <div className="card-heading">
          <div><div className="section-kicker">CORPUS</div><h3>Recently indexed papers</h3></div>
          <button className="text-button" onClick={props.onOpenCorpus} type="button">View corpus <span>→</span></button>
        </div>
        <DocumentTable documents={documents.slice(0, 5)} compact />
      </section>

      <section className="surface-card">
        <div className="card-heading">
          <div><div className="section-kicker">GRAPH INDEX</div><h3>Indexed graph data</h3></div>
          <span className="subtle-tag">{graphStatus?.status ?? "Unavailable"}</span>
        </div>
        <div className="stat-grid graph-stats">
          <StatCard label="Graph papers" value={formatNumber(graphStatus?.documents_indexed)} detail="Document nodes" />
          <StatCard label="Graph chunks" value={formatNumber(graphStatus?.chunks_indexed)} detail="Passage nodes" />
          <StatCard label="Entity nodes" value={formatNumber(graphStatus?.entities_indexed)} detail="Type-aware canonical names" />
          <StatCard label="Claim nodes" value={formatNumber(graphStatus?.claims_indexed)} detail="Source-backed relations" />
        </div>
      </section>
    </section>
  );
}
