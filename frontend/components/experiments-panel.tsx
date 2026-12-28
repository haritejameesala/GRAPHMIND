import type { EvaluationRun, WorkspaceOverview } from "../lib/types";

function formatMetric(value: number | null): string {
  return value == null ? "—" : value.toFixed(3);
}

function formatNumber(value: number | null): string {
  return value == null ? "—" : value.toLocaleString("en-IN");
}

function formatDate(value: string): string {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime())
    ? "Unknown date"
    : parsed.toLocaleDateString(undefined, {
        day: "2-digit",
        month: "short",
        year: "numeric",
      });
}

export function ExperimentsPanel(props: { overview: WorkspaceOverview | null }) {
  const runs: EvaluationRun[] = props.overview?.recent_runs ?? [];
  const curated = props.overview?.benchmark.cases_curated ?? 0;
  const target = props.overview?.benchmark.target_cases ?? 30;

  return (
    <section className="page-content">
      <div className="intro-block">
        <div className="section-kicker">MEASUREMENT HISTORY</div>
        <h2>Retrieval experiments</h2>
        <p>Inspect persisted metrics from the evaluation harness. Scores are shown only for runs that were actually executed and stored.</p>
      </div>

      <section className="surface-card">
        <div className="card-heading">
          <div><div className="section-kicker">RECENT RUNS</div><h3>Evaluation history</h3></div>
          <span className="subtle-tag">{runs.length.toLocaleString("en-IN")} runs</span>
        </div>
        {runs.length > 0 ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Experiment</th><th>Dataset</th><th>Recall@5</th><th>MRR</th><th>nDCG@5</th><th>P95 ms</th><th>Date</th></tr>
              </thead>
              <tbody>
                {runs.map((run) => (
                  <tr key={run.id}>
                    <td><strong>{run.experiment_name}</strong><small>{run.embedding_model}</small></td>
                    <td>{run.dataset_version}</td>
                    <td>{formatMetric(run.recall_at_5)}</td>
                    <td>{formatMetric(run.mrr)}</td>
                    <td>{formatMetric(run.ndcg_at_5)}</td>
                    <td>{formatNumber(run.p95_latency_ms)}</td>
                    <td>{formatDate(run.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="empty-state compact-empty">
            <div className="empty-mark">⌁</div>
            <strong>No experiment runs yet</strong>
            <span>Curate the golden set, then run the retrieval evaluation from the project root.</span>
          </div>
        )}
      </section>

      <section className="surface-card benchmark-callout">
        <div>
          <div className="section-kicker">GOLDEN DATASET</div>
          <h3>{target} source-grounded cases are the target</h3>
          <p>10 single-hop, 15 multi-hop and 5 unanswerable questions. Every answerable case needs an expected answer, atomic claims, a verified PDF page and a verbatim source quote.</p>
          <p className="method-note">The UI displays persisted experiment history; it does not trigger a long-running benchmark inside the API process.</p>
        </div>
        <div className="benchmark-state">
          <strong>{curated} / {target}</strong>
          <span>curated cases</span>
        </div>
      </section>
    </section>
  );
}
