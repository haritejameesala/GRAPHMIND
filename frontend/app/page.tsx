export default function Home() {
  return (
    <main>
      <div className="eyebrow">Research intelligence · Stage 1</div>
      <h1>GraphMind</h1>
      <p className="lead">
        An evaluation-driven research knowledge platform. We are establishing
        the local infrastructure and golden benchmark before adding retrieval
        complexity.
      </p>

      <section className="panel" aria-labelledby="status-heading">
        <div className="status">FOUNDATION IN PROGRESS</div>
        <h2 id="status-heading">Build status</h2>
        <div className="grid">
          <article className="card">
            <h3>Backend API</h3>
            <p>FastAPI service scaffolded. Health and database-readiness endpoints are available.</p>
          </article>
          <article className="card">
            <h3>Database</h3>
            <p>PostgreSQL with pgvector. The initial schema supports documents, 768-dimensional embeddings and experiment records.</p>
          </article>
          <article className="card">
            <h3>Evaluation</h3>
            <p>Golden-set format and validator are defined. Source-grounded benchmark cases are being curated.</p>
          </article>
          <article className="card">
            <h3>Retrieval</h3>
            <p>Dense RAG is the first measured baseline. Hybrid and graph retrieval are intentionally not enabled yet.</p>
          </article>
        </div>
      </section>

      <footer>GraphMind · A measured progression from Dense RAG to GraphRAG.</footer>
    </main>
  );
}
