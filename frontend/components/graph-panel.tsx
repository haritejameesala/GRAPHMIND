"use client";
import type { FormEvent } from "react";

import { useCallback, useEffect, useState } from "react";
import type {
  GraphEntity,
  GraphEntityDetail,
  GraphIndexStatus,
  SearchResponse,
  WorkspaceOverview,
} from "../lib/types";
import { graphmindApi } from "../lib/api";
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
  const [query, setQuery] = useState("");
  const [maxHops, setMaxHops] = useState(2);
  const [searchBusy, setSearchBusy] = useState(false);
  const [searchResult, setSearchResult] = useState<SearchResponse | null>(null);
  const [searchError, setSearchError] = useState("");
  const [entityQuery, setEntityQuery] = useState("");
  const [entities, setEntities] = useState<GraphEntity[]>([]);
  const [selectedEntity, setSelectedEntity] = useState<GraphEntityDetail | null>(null);
  const [entityBusy, setEntityBusy] = useState(false);
  const [entityError, setEntityError] = useState("");

  const graphAvailable =
    props.overview?.graph_available === true && props.graphStatus?.status === "ready";
  const graphChunks = props.graphStatus?.chunks_indexed ?? 0;
  const corpusChunks = props.overview?.corpus.chunks ?? 0;
  const indexLooksStale = graphAvailable && graphChunks !== corpusChunks;
  const jobs = props.graphStatus?.jobs;

  const loadEntities = useCallback(async (value: string) => {
    try {
      const response = await graphmindApi.graphEntities(value, 30);
      setEntities(response.entities);
      setEntityError("");
    } catch (error) {
      setEntityError(error instanceof Error ? error.message : "Entity search failed.");
    }
  }, []);

  useEffect(() => {
    if (graphAvailable) void loadEntities(entityQuery);
  }, [graphAvailable, entityQuery, loadEntities, props.graphStatus?.entities_indexed]);

  async function runGraphSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (query.trim().length < 3) return;
    setSearchBusy(true);
    setSearchError("");
    try {
      const response = await graphmindApi.search("graph", query.trim(), 8, maxHops);
      setSearchResult(response);
    } catch (error) {
      setSearchError(error instanceof Error ? error.message : "Graph search failed.");
      setSearchResult(null);
    } finally {
      setSearchBusy(false);
    }
  }

  async function openEntity(entityId: string) {
    setEntityBusy(true);
    setEntityError("");
    try {
      setSelectedEntity(await graphmindApi.graphEntity(entityId));
    } catch (error) {
      setEntityError(error instanceof Error ? error.message : "Could not load entity details.");
    } finally {
      setEntityBusy(false);
    }
  }

  return (
    <section className="page-content graph-explorer">
      <div className="intro-block">
        <div className="section-kicker">NEO4J · KNOWLEDGE GRAPH</div>
        <h2>Trace relationships across research papers.</h2>
        <p>GraphRAG starts with Neo4j vector seeds, expands through source-backed claims, and brings connected passages into the same evidence-grounded context as PostgreSQL hybrid search.</p>
      </div>

      <div className="stat-grid graph-stats">
        <StatCard label="Documents" value={formatNumber(props.graphStatus?.documents_indexed)} detail="Document nodes" />
        <StatCard label="Passages" value={formatNumber(props.graphStatus?.chunks_indexed)} detail="Vector-indexed chunks" />
        <StatCard label="Entities" value={formatNumber(props.graphStatus?.entities_indexed)} detail="Canonical research entities" />
        <StatCard label="Claims" value={formatNumber(props.graphStatus?.claims_indexed)} detail="Provenance-backed relations" />
      </div>

      <div className="graph-health-row">
        <span className={graphAvailable ? "service-indicator is-ready" : "service-indicator is-warning"}>
          <span />{graphAvailable ? "NEO4J CONNECTED" : "NEO4J UNAVAILABLE"}
        </span>
        <span className="graph-health-detail">Vector index: {props.graphStatus?.vector_index_state ?? "unknown"}</span>
        <span className="graph-health-detail">Entity full-text index: {props.graphStatus?.fulltext_index_state ?? "unknown"}</span>
        <span className="graph-health-detail">Extraction worker: {props.graphStatus?.worker_running ? "running" : "not running"}</span>
      </div>

      <section className="surface-card graph-search-card">
        <div className="card-heading">
          <div><div className="section-kicker">MULTI-HOP RETRIEVAL</div><h3>Search connected evidence</h3></div>
          <span className="subtle-tag">Hybrid + GraphRAG</span>
        </div>
        <form className="graph-query-form" onSubmit={runGraphSearch}>
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="e.g. Which datasets are used to evaluate methods introduced by this paper?"
            aria-label="GraphRAG query"
            minLength={3}
          />
          <label className="graph-hop-control">
            <span>Claim hops</span>
            <select value={maxHops} onChange={(event) => setMaxHops(Number(event.target.value))}>
              <option value={1}>1 hop</option>
              <option value={2}>2 hops</option>
              <option value={3}>3 hops</option>
            </select>
          </label>
          <button className="primary-button" type="submit" disabled={!graphAvailable || searchBusy || query.trim().length < 3}>
            {searchBusy ? "Searching…" : "Explore graph"} <span>→</span>
          </button>
        </form>
        {searchError ? <div className="notice notice-error">{searchError}</div> : null}
        {searchResult ? (
          <div className="graph-result-summary">
            <div className="graph-result-metrics">
              <span><strong>{formatNumber(searchResult.hybrid_candidates)}</strong> hybrid candidates</span>
              <span><strong>{formatNumber(searchResult.graph_candidates)}</strong> graph candidates</span>
              <span><strong>{formatNumber(searchResult.graph_expanded_results)}</strong> graph-expanded passages</span>
              <span><strong>{formatNumber(searchResult.claims_in_results)}</strong> claims in results</span>
            </div>
            {searchResult.results.length ? searchResult.results.map((result) => (
              <article className="graph-evidence-card" key={result.chunk_id}>
                <div className="graph-evidence-heading">
                  <strong>{result.title || "Untitled paper"}</strong>
                  <span>PDF page {result.page_number ?? "—"}</span>
                </div>
                <p>{result.content}</p>
                {result.seed_entities?.length || result.connected_entities?.length ? (
                  <div className="graph-entity-tags">
                    {Array.from(new Set([...(result.seed_entities ?? []), ...(result.connected_entities ?? [])])).slice(0, 8).map((name) => (
                      <span key={name}>{name}</span>
                    ))}
                  </div>
                ) : null}
                {result.graph_claims?.length ? (
                  <div className="graph-claim-list">
                    {result.graph_claims.slice(0, 4).map((claim, index) => (
                      <div className="graph-claim" key={`${claim.source_chunk_id ?? result.chunk_id}-${index}`}>
                        <strong>{claim.subject} <span>→ {claim.predicate} →</span> {claim.object}</strong>
                        <blockquote>“{claim.evidence_quote}”</blockquote>
                        <small>{claim.source_title ?? result.title} · page {claim.source_page ?? "—"} · {claim.polarity.toLowerCase()}</small>
                      </div>
                    ))}
                  </div>
                ) : <div className="graph-no-claim">Hybrid match; no connected claim path was found for this passage.</div>}
                {result.source_url ? <a href={result.source_url} target="_blank" rel="noreferrer">Open source paper ↗</a> : null}
              </article>
            )) : <p className="method-note">No relevant passages were retrieved. Try a broader query or add more papers to the corpus.</p>}
          </div>
        ) : null}
      </section>

      <section className="surface-card graph-action-card">
        <div className="graph-icon">↻</div>
        <div className="graph-action-copy">
          <h3>Queue a graph projection rebuild</h3>
          <p>Re-enqueue documents for extraction and idempotent Neo4j projection. Current graph data remains available while documents are processed.</p>
        </div>
        <button className="primary-button" onClick={props.onRebuild} disabled={props.busy || !graphAvailable} type="button">
          {props.busy ? "Queueing…" : "Queue reindex"} <span>→</span>
        </button>
      </section>
      <div className="graph-job-strip">
        <span>Queued <strong>{formatNumber(jobs?.queued)}</strong></span>
        <span>Processing <strong>{formatNumber(jobs?.processing)}</strong></span>
        <span>Retrying <strong>{formatNumber(jobs?.retrying)}</strong></span>
        <span>Completed <strong>{formatNumber(jobs?.completed)}</strong></span>
        <span>Dead-letter <strong>{formatNumber(jobs?.dead)}</strong></span>
      </div>
      {props.message ? <div className="notice">{props.message}</div> : null}
      {!graphAvailable ? <div className="notice notice-error">Configure the Neo4j connection and vector index before using the graph explorer.</div> : null}
      {indexLooksStale ? <div className="notice">Neo4j has {formatNumber(graphChunks)} passages; PostgreSQL has {formatNumber(corpusChunks)}. Queue a reindex to catch up.</div> : null}

      <section className="surface-card graph-browser-card">
        <div className="card-heading">
          <div><div className="section-kicker">ENTITY EXPLORER</div><h3>Browse the research graph</h3></div>
          <span className="subtle-tag">Entity · claim · source</span>
        </div>
        <input
          className="graph-entity-search"
          value={entityQuery}
          onChange={(event) => setEntityQuery(event.target.value)}
          placeholder="Filter entities by canonical name…"
          aria-label="Filter graph entities"
        />
        {entityError ? <div className="notice notice-error">{entityError}</div> : null}
        <div className="graph-browser-layout">
          <div className="graph-entity-list">
            {entities.length ? entities.map((entity) => (
              <button className="graph-entity-item" key={entity.entity_id} onClick={() => void openEntity(entity.entity_id)} type="button">
                <span><strong>{entity.name}</strong><small>{entity.entity_type}</small></span>
                <small>{formatNumber(entity.evidence_chunks)} sources</small>
              </button>
            )) : <p className="method-note">No indexed entities match this query.</p>}
          </div>
          <div className="graph-entity-detail">
            {entityBusy ? <p className="method-note">Loading entity relationships…</p> : selectedEntity ? (
              <>
                <div className="section-kicker">{selectedEntity.entity_type}</div>
                <h4>{selectedEntity.name}</h4>
                {selectedEntity.relationships.length ? selectedEntity.relationships.map((relationship, index) => (
                  <article className="graph-detail-claim" key={`${relationship.predicate}-${index}`}>
                    <strong>{relationship.subject} <span>{relationship.predicate}</span> {relationship.object}</strong>
                    <p>“{relationship.evidence_quote}”</p>
                    <small>{relationship.polarity.toLowerCase()} · confidence {relationship.confidence.toFixed(2)}</small>
                    {relationship.sources.map((source) => (
                      <small className="graph-detail-source" key={source.chunk_id ?? `${source.title}-${source.page_number}`}>
                        {source.title ?? "Research paper"} · page {source.page_number ?? "—"}
                      </small>
                    ))}
                  </article>
                )) : <p className="method-note">No supported relationships are currently indexed for this entity.</p>}
              </>
            ) : <p className="method-note">Select an entity to inspect its incoming and outgoing claims with supporting paper and page references.</p>}
          </div>
        </div>
      </section>

      <section className="surface-card">
        <div className="card-heading">
          <div><div className="section-kicker">GRAPH SCHEMA</div><h3>Evidence-aware claim model</h3></div>
          <span className="subtle-tag">Versioned extraction</span>
        </div>
        <div className="graph-schema graph-schema-expanded">
          <div className="schema-node document-node"><strong>Document</strong><small>title · source URL</small></div>
          <div className="schema-edge"><span>HAS_CHUNK</span><i /></div>
          <div className="schema-node chunk-node"><strong>Chunk</strong><small>page · content · vector</small></div>
          <div className="schema-edge"><span>MENTIONS</span><i /></div>
          <div className="schema-node concept-node"><strong>Entity</strong><small>canonical name · type</small></div>
        </div>
        <div className="graph-schema graph-schema-expanded graph-claim-schema">
          <div className="schema-node concept-node"><strong>Subject Entity</strong></div>
          <div className="schema-edge"><span>SUBJECT_OF</span><i /></div>
          <div className="schema-node claim-node"><strong>Claim</strong><small>predicate · quote · confidence · polarity</small></div>
          <div className="schema-edge"><span>OBJECT</span><i /></div>
          <div className="schema-node concept-node"><strong>Object Entity</strong></div>
        </div>
        <p className="method-note">Claim nodes are reified so multiple passages can support the same relation and contradictory statements can coexist without overwriting provenance.</p>
      </section>
    </section>
  );
}
