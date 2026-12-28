import type { GraphIndexStatus, WorkspaceOverview } from "../lib/types";
import { StatCard } from "./shared";

function formatNumber(value: number | null | undefined): string {
  return value == null ? "—" : value.toLocaleString("en-IN");
}

export function GraphPanel(props: {
  overview: WorkspaceOverview | null;
  graphStatus: GraphIndexStatus | null;
  busy: boolean;
  message: string;
  onRebuild: () => void;
}) {
  const graphAvailable = props.overview?.graph_available === true && props.graphStatus !== null;
  const graphChunks = props.graphStatus?.chunks_indexed ?? 0;
  const corpusChunks = props.overview?.corpus.chunks ?? 0;
  const indexLooksStale = graphAvailable && graphChunks !== corpusChunks;

  return (
    <section className="page-content">
      <div className="intro-block">
        <div className="section-kicker">NEO4J · GRAPH INDEX</div>
        <h2>Connect concepts across papers.</h2>
        <p>Build a lexical concept co-occurrence graph from PostgreSQL chunks, then use matched concepts and neighboring chunks for experimental graph-assisted retrieval.</p>
      </div>

      <div className="stat-grid graph-stats">
        <StatCard label="Graph papers" value={formatNumber(props.graphStatus?.documents_indexed)} detail="Document nodes indexed" />
        <StatCard label="Graph chunks" value={formatNumber(props.graphStatus?.chunks_indexed)} detail="Passage nodes indexed" />
        <StatCard label="Concept nodes" value={formatNumber(props.graphStatus?.concepts_indexed)} detail="Normalized title terms and technical tokens" />
        <StatCard label="Graph service" value={graphAvailable ? "Connected" : "Offline"} detail="Neo4j driver availability" />
      </div>

      <section className="surface-card graph-action-card">
        <div className="graph-icon">⌘</div>
        <div className="graph-action-copy">
          <h3>Build or refresh the graph index</h3>
          <p>Reindexing reads the PostgreSQL corpus and replaces only GraphMind-labelled nodes in Neo4j. It does not delete relational documents or vectors.</p>
        </div>
        <button
          className="primary-button"
          onClick={props.onRebuild}
          disabled={props.busy || !graphAvailable}
          type="button"
        >
          {props.busy ? "Building graph…" : "Rebuild graph index"} <span>→</span>
        </button>
      </section>

      {!graphAvailable ? (
        <div className="notice notice-error">Neo4j is unavailable. Start the graph service and refresh the workspace before rebuilding the index.</div>
      ) : indexLooksStale ? (
        <div className="notice">
          The graph index contains {formatNumber(graphChunks)} chunks while PostgreSQL contains {formatNumber(corpusChunks)}. Rebuild the graph after corpus changes.
        </div>
      ) : null}
      {props.message ? <div className="notice">{props.message}</div> : null}

      <section className="surface-card">
        <div className="card-heading">
          <div><div className="section-kicker">GRAPH MODEL</div><h3>Node and relationship design</h3></div>
          <span className="subtle-tag">Deterministic extraction</span>
        </div>
        <div className="graph-schema">
          <div className="schema-node document-node"><strong>ResearchPaper</strong><small>arXiv ID · title</small></div>
          <div className="schema-edge"><span>HAS_CHUNK</span><i /></div>
          <div className="schema-node chunk-node"><strong>Chunk</strong><small>page · passage text</small></div>
          <div className="schema-edge"><span>MENTIONS</span><i /></div>
          <div className="schema-node concept-node"><strong>Concept</strong><small>normalized term</small></div>
        </div>
        <p className="method-note">Concept extraction uses title terms and acronym/model-token patterns. The graph records lexical co-occurrence, not verified semantic relationships.</p>
      </section>
    </section>
  );
}
