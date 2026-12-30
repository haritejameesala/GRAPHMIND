import type {
  AnswerResponse,
  GraphIndexStatus,
  LivenessResponse,
  ReadinessResponse,
  RetrievalMode,
  SearchResponse,
  WorkspaceOverview,
  DocumentRecord,
  GraphEntity,
  GraphEntityDetail,
  GraphReindexResponse,
} from "./types";

// Browser requests stay same-origin. The Next.js route handler forwards the
// request to FastAPI and attaches the private API key on the server.
export const API_BASE = "/api/graphmind";
export const API_DOCS_URL =
  process.env.NEXT_PUBLIC_API_DOCS_URL || "http://localhost:8000/docs";

async function request<T>(
  path: string,
  init: RequestInit = {},
  timeoutMs = 30_000,
): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(API_BASE + path, {
      ...init,
      signal: init.signal || controller.signal,
      cache: "no-store",
    });

    if (response.status === 204) {
      return undefined as T;
    }

    const raw = await response.text();
    let payload: unknown = raw;

    if (raw && response.headers.get("content-type")?.includes("application/json")) {
      try {
        payload = JSON.parse(raw);
      } catch {
        payload = raw;
      }
    }

    if (!response.ok) {
      const detail =
        payload && typeof payload === "object" && "detail" in payload
          ? (payload as { detail: unknown }).detail
          : payload;
      let message = "Request failed with status " + response.status;

      if (typeof detail === "string") {
        message = detail;
      } else if (Array.isArray(detail)) {
        message = detail
          .map((item) => {
            if (item && typeof item === "object" && "msg" in item) {
              return String((item as { msg: unknown }).msg);
            }
            return JSON.stringify(item);
          })
          .join("; ");
      } else if (detail) {
        message = JSON.stringify(detail);
      }

      throw new Error(message);
    }

    return payload as T;
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") {
      throw new Error("The request timed out. The first local embedding-model load can take longer; retry after the model is ready.");
    }
    if (error instanceof TypeError) {
      throw new Error("Cannot reach the GraphMind API proxy. Check that the frontend and backend services are running.");
    }
    throw error;
  } finally {
    window.clearTimeout(timeout);
  }
}

function jsonRequest(body: unknown): RequestInit {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}

export const graphmindApi = {
  liveness: () => request<LivenessResponse>("/health/live"),
  readiness: () => request<ReadinessResponse>("/health/ready"),
  overview: () => request<WorkspaceOverview>("/v1/metrics/overview"),
  documents: (limit = 250) =>
    request<{ documents: DocumentRecord[]; count: number }>(
      "/v1/documents?limit=" + String(limit),
    ),
  graphStatus: () => request<GraphIndexStatus>("/v1/graph/status"),

  search: (mode: RetrievalMode, query: string, topK = 5, maxHops = 2) => {
    const path = mode === "graph" ? "/v1/search/graph" : "/v1/search/" + mode;
    const body =
      mode === "hybrid"
        ? { query, top_k: topK, candidate_k: 20, rrf_k: 60 }
        : mode === "graph"
          ? { query, top_k: topK, candidate_k: 20, rrf_k: 60, max_hops: maxHops }
          : { query, top_k: topK };

    return request<SearchResponse>(path, jsonRequest(body), 120_000);
  },

  answer: (question: string, mode: RetrievalMode, topK = 5) =>
    request<AnswerResponse>(
      "/v1/answers",
      jsonRequest({
        question,
        retrieval_mode: mode,
        top_k: topK,
        candidate_k: 20,
        max_hops: 2,
      }),
      180_000,
    ),

  uploadDocument: (input: {
    file: File;
    title: string;
    arxivId: string;
    publicationYear: string;
  }) => {
    const body = new FormData();
    body.append("file", input.file);
    body.append("title", input.title);
    if (input.arxivId.trim()) body.append("arxiv_id", input.arxivId.trim());
    if (input.publicationYear.trim()) {
      body.append("publication_year", input.publicationYear.trim());
    }

    return request<{
      document_id: string;
      duplicate: boolean;
      pages_extracted?: number;
      chunks_created: number;
      embedding_model?: string;
      graph_job_id?: string;
      graph_job_status?: string;
    }>("/v1/documents/upload", { method: "POST", body }, 600_000);
  },

  graphEntities: (query = "", limit = 30) =>
    request<{ entities: GraphEntity[]; count: number }>(
      "/v1/graph/entities?q=" + encodeURIComponent(query) + "&limit=" + String(limit),
    ),
  graphEntity: (entityId: string) =>
    request<GraphEntityDetail>("/v1/graph/entities/" + encodeURIComponent(entityId)),
  graphJobs: () => request<{ jobs: GraphIndexStatus["jobs"] }>("/v1/graph/jobs"),
  rebuildGraph: () =>
    request<GraphReindexResponse>(
      "/v1/graph/reindex",
      { method: "POST" },
      120_000,
    ),
};
