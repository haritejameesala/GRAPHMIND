"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";

import { CorpusPanel } from "../components/corpus-panel";
import { ExperimentsPanel } from "../components/experiments-panel";
import { GraphPanel } from "../components/graph-panel";
import { OverviewPanel } from "../components/overview-panel";
import { ResearchPanel } from "../components/research-panel";
import { API_BASE, API_DOCS_URL, graphmindApi } from "../lib/api";
import type {
  AnswerResponse,
  DocumentRecord,
  GraphIndexStatus,
  RetrievalMode,
  SearchResult,
  ServiceHealth,
  WorkspaceOverview,
  WorkspaceTab,
} from "../lib/types";

const navigation: Array<{
  id: WorkspaceTab;
  label: string;
  hint: string;
  glyph: string;
}> = [
  { id: "overview", label: "Overview", hint: "Workspace status", glyph: "◫" },
  { id: "ask", label: "Research assistant", hint: "Search and ask", glyph: "⌕" },
  { id: "corpus", label: "Corpus", hint: "Papers and ingestion", glyph: "▤" },
  { id: "graph", label: "Knowledge graph", hint: "Concept connections", glyph: "⌘" },
  { id: "experiments", label: "Experiments", hint: "Evaluation history", glyph: "⌁" },
];

const initialHealth: ServiceHealth = {
  live: "checking",
  database: "checking",
  message: null,
};

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof Error ? error.message : fallback;
}

export default function Home() {
  const [tab, setTab] = useState<WorkspaceTab>("overview");
  const [overview, setOverview] = useState<WorkspaceOverview | null>(null);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [graphStatus, setGraphStatus] = useState<GraphIndexStatus | null>(null);
  const [health, setHealth] = useState<ServiceHealth>(initialHealth);
  const [workspaceError, setWorkspaceError] = useState("");

  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<RetrievalMode>("hybrid");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [answer, setAnswer] = useState<AnswerResponse | null>(null);
  const [searchMeta, setSearchMeta] = useState("");
  const [searchError, setSearchError] = useState("");
  const [searchBusy, setSearchBusy] = useState(false);

  const [paperTitle, setPaperTitle] = useState("");
  const [arxivId, setArxivId] = useState("");
  const [publicationYear, setPublicationYear] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadMessage, setUploadMessage] = useState("");
  const [documentFilter, setDocumentFilter] = useState("");

  const [graphBusy, setGraphBusy] = useState(false);
  const [graphMessage, setGraphMessage] = useState("");

  const refreshWorkspace = useCallback(async () => {
    setWorkspaceError("");

    const [liveResult, readyResult, overviewResult, documentsResult, graphResult] =
      await Promise.allSettled([
        graphmindApi.liveness(),
        graphmindApi.readiness(),
        graphmindApi.overview(),
        graphmindApi.documents(),
        graphmindApi.graphStatus(),
      ]);

    const live = liveResult.status === "fulfilled" ? "online" : "offline";
    const database = readyResult.status === "fulfilled" ? "ready" : "unavailable";
    const healthError =
      readyResult.status === "rejected"
        ? errorMessage(readyResult.reason, "Database readiness check failed.")
        : liveResult.status === "rejected"
          ? errorMessage(liveResult.reason, "API liveness check failed.")
          : null;

    setHealth({ live, database, message: healthError });

    if (overviewResult.status === "fulfilled") {
      setOverview(overviewResult.value);
    } else {
      setWorkspaceError(errorMessage(overviewResult.reason, "Could not load workspace metrics."));
    }

    if (documentsResult.status === "fulfilled") {
      setDocuments(documentsResult.value.documents);
    } else if (overviewResult.status === "fulfilled") {
      setWorkspaceError(errorMessage(documentsResult.reason, "Could not load the paper catalogue."));
    }

    setGraphStatus(graphResult.status === "fulfilled" ? graphResult.value : null);
  }, []);

  useEffect(() => {
    void refreshWorkspace();
    const intervalId = window.setInterval(() => void refreshWorkspace(), 30_000);
    return () => window.clearInterval(intervalId);
  }, [refreshWorkspace]);

  const filteredDocuments = useMemo(() => {
    const term = documentFilter.trim().toLowerCase();
    if (!term) return documents;

    return documents.filter((paper) =>
      [paper.title, paper.arxiv_id || ""].some((value) =>
        value.toLowerCase().includes(term),
      ),
    );
  }, [documents, documentFilter]);

  async function runSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const question = query.trim();
    if (question.length < 3) return;

    setSearchBusy(true);
    setSearchError("");
    setSearchMeta("");
    setResults([]);
    setAnswer(null);

    try {
      const response = await graphmindApi.search(mode, question);
      setResults(response.results || []);
      setSearchMeta(response.note || response.retrieval);
    } catch (error) {
      setSearchError(errorMessage(error, "Retrieval failed."));
    } finally {
      setSearchBusy(false);
    }
  }

  async function generateAnswer() {
    const question = query.trim();
    if (question.length < 3) return;

    setSearchBusy(true);
    setSearchError("");
    setSearchMeta("");
    setResults([]);
    setAnswer(null);

    try {
      const response = await graphmindApi.answer(question, mode);
      setAnswer(response);
    } catch (error) {
      setSearchError(errorMessage(error, "Answer generation failed."));
    } finally {
      setSearchBusy(false);
    }
  }

  async function uploadPaper(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!selectedFile) {
      setUploadMessage("Choose a PDF file before submitting.");
      return;
    }
    if (paperTitle.trim().length < 2) {
      setUploadMessage("Enter the paper title.");
      return;
    }
    if (selectedFile.size > 50 * 1024 * 1024) {
      setUploadMessage("The PDF exceeds the 50 MiB upload limit.");
      return;
    }

    setUploading(true);
    setUploadMessage("");

    try {
      const result = await graphmindApi.uploadDocument({
        file: selectedFile,
        title: paperTitle.trim(),
        arxivId,
        publicationYear,
      });

      setUploadMessage(
        result.duplicate
          ? "This PDF is already present in the corpus. No duplicate chunks were created."
          : "Indexed " +
              String(result.pages_extracted ?? 0) +
              " pages into " +
              String(result.chunks_created) +
              " chunks.",
      );
      setPaperTitle("");
      setArxivId("");
      setPublicationYear("");
      setSelectedFile(null);

      const fileInput = document.getElementById("paper-file") as HTMLInputElement | null;
      if (fileInput) fileInput.value = "";

      await refreshWorkspace();
    } catch (error) {
      setUploadMessage(errorMessage(error, "PDF ingestion failed."));
    } finally {
      setUploading(false);
    }
  }

  function onFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] || null;
    setSelectedFile(file);
    setUploadMessage("");
  }

  async function rebuildGraph() {
    setGraphBusy(true);
    setGraphMessage("");

    try {
      const result = await graphmindApi.rebuildGraph();
      setGraphMessage(
        "Indexed " +
          String(result.documents_indexed) +
          " papers, " +
          String(result.chunks_indexed) +
          " chunks and " +
          String(result.concepts_indexed) +
          " concepts.",
      );
      await refreshWorkspace();
    } catch (error) {
      setGraphMessage(errorMessage(error, "Graph index rebuild failed."));
    } finally {
      setGraphBusy(false);
    }
  }

  const activePage = navigation.find((item) => item.id === tab);
  const apiOnline = health.live === "online";
  const databaseReady = health.database === "ready";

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
          {navigation.map((item) => (
            <button
              key={item.id}
              className={"nav-item " + (tab === item.id ? "active" : "")}
              onClick={() => setTab(item.id)}
              type="button"
              aria-current={tab === item.id ? "page" : undefined}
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
            <span className={"pulse-dot " + (apiOnline && databaseReady ? "online" : "")} />
            <span>
              {health.live === "checking"
                ? "Checking API"
                : apiOnline && databaseReady
                  ? "API and database ready"
                  : apiOnline
                    ? "API online · database unavailable"
                    : "API offline"}
            </span>
          </div>
          <div className="sidebar-footnote">Local-first research workspace</div>
          <a className="docs-link" href={API_DOCS_URL} target="_blank" rel="noreferrer">
            API documentation <span>↗</span>
          </a>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div>
            <div className="breadcrumb">
              GraphMind <span>/</span> {activePage?.label}
            </div>
            <h1>{tab === "overview" ? "Research workspace" : activePage?.label}</h1>
          </div>
          <div className="topbar-actions">
            <span className={"service-indicator " + (apiOnline && databaseReady ? "is-ready" : "is-warning")}>
              <span />
              {health.live === "checking"
                ? "CHECKING SERVICES"
                : apiOnline && databaseReady
                  ? "API · DATABASE READY"
                  : apiOnline
                    ? "DATABASE UNAVAILABLE"
                    : "API OFFLINE"}
            </span>
            <button
              className="icon-button"
              type="button"
              onClick={() => void refreshWorkspace()}
              aria-label="Refresh workspace"
              title="Refresh API status and workspace data"
            >
              ↻
            </button>
          </div>
        </header>

        {workspaceError ? (
          <div className="notice notice-error">
            <strong>Workspace data could not be refreshed</strong>
            <span>{workspaceError}</span>
          </div>
        ) : null}
        {health.message ? (
          <div className="notice notice-error">
            <strong>Service health check</strong>
            <span>{health.message}</span>
          </div>
        ) : null}

        {tab === "overview" ? (
          <OverviewPanel
            overview={overview}
            documents={documents}
            graphStatus={graphStatus}
            onAsk={() => setTab("ask")}
            onOpenCorpus={() => setTab("corpus")}
          />
        ) : null}

        {tab === "ask" ? (
          <ResearchPanel
            query={query}
            onQueryChange={setQuery}
            mode={mode}
            onModeChange={setMode}
            onSearch={runSearch}
            onGenerateAnswer={() => void generateAnswer()}
            busy={searchBusy}
            error={searchError}
            searchMeta={searchMeta}
            results={results}
            answer={answer}
          />
        ) : null}

        {tab === "corpus" ? (
          <CorpusPanel
            documents={filteredDocuments}
            filter={documentFilter}
            onFilterChange={setDocumentFilter}
            selectedFile={selectedFile}
            onFileChange={onFileChange}
            paperTitle={paperTitle}
            onTitleChange={setPaperTitle}
            arxivId={arxivId}
            onArxivIdChange={setArxivId}
            publicationYear={publicationYear}
            onPublicationYearChange={setPublicationYear}
            onUpload={uploadPaper}
            uploading={uploading}
            uploadMessage={uploadMessage}
          />
        ) : null}

        {tab === "graph" ? (
          <GraphPanel
            overview={overview}
            graphStatus={graphStatus}
            busy={graphBusy}
            message={graphMessage}
            onRebuild={() => void rebuildGraph()}
          />
        ) : null}

        {tab === "experiments" ? <ExperimentsPanel overview={overview} /> : null}

        <footer className="page-footer">
          <span>GraphMind · Evaluation-driven research retrieval</span>
          <span>API endpoint · {API_BASE}</span>
        </footer>
      </main>
    </div>
  );
}
