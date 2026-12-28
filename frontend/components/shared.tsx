import type { DocumentRecord, RetrievalMode, SearchResult } from "../lib/types";

export function StatCard(props: {
  label: string;
  value: string;
  detail: string;
}) {
  return (
    <article className="stat-card">
      <span>{props.label}</span>
      <strong>{props.value}</strong>
      <small>{props.detail}</small>
    </article>
  );
}

export function DocumentTable(props: {
  documents: DocumentRecord[];
  compact?: boolean;
}) {
  if (props.documents.length === 0) {
    return <div className="empty-inline">No indexed papers match this view.</div>;
  }

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Paper</th>
            <th>arXiv ID</th>
            <th>Pages</th>
            <th>Chunks</th>
            {!props.compact && <th>Source</th>}
          </tr>
        </thead>
        <tbody>
          {props.documents.map((paper) => (
            <tr key={paper.id}>
              <td>
                <strong>{paper.title}</strong>
                {paper.publication_year ? <small>{paper.publication_year}</small> : null}
              </td>
              <td>{paper.arxiv_id || "—"}</td>
              <td>{paper.pages_with_text.toLocaleString("en-IN")}</td>
              <td>{paper.chunk_count.toLocaleString("en-IN")}</td>
              {!props.compact && (
                <td>
                  {paper.source_url ? (
                    <a className="source-link" href={paper.source_url} target="_blank" rel="noreferrer">
                      Open ↗
                    </a>
                  ) : "—"}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ResultCard(props: {
  result: SearchResult;
  rank: number;
  mode: RetrievalMode;
}) {
  const { result, rank, mode } = props;
  let score = "Retrieved evidence";

  if (mode === "dense" && result.similarity != null) {
    score = "Cosine " + result.similarity.toFixed(4);
  } else if (mode === "hybrid" && result.rrf_score != null) {
    score = "RRF " + result.rrf_score.toFixed(5);
  } else if (mode === "graph" && result.graph_score != null) {
    score = "Graph score " + result.graph_score;
  }

  return (
    <article className="result-card">
      <div className="result-topline">
        <span className="rank-label">RANK {String(rank).padStart(2, "0")}</span>
        <span>{result.arxiv_id || "Unknown source"} · PDF page {result.page_number ?? "—"}</span>
      </div>
      <h3>{result.title}</h3>
      <p>{result.content}</p>
      <div className="result-bottom">
        <span>{score}</span>
        {result.retrieval_ranks ? (
          <span>
            Channels: {Object.entries(result.retrieval_ranks)
              .map(([name, value]) => name + " #" + value)
              .join(" · ")}
          </span>
        ) : null}
        {result.source_url ? (
          <a href={result.source_url} target="_blank" rel="noreferrer">Open paper ↗</a>
        ) : null}
      </div>
      {result.matched_concepts && result.matched_concepts.length > 0 ? (
        <div className="concept-tags">
          {result.matched_concepts.map((concept) => <span key={concept}>{concept}</span>)}
        </div>
      ) : null}
    </article>
  );
}
