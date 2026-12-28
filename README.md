# GraphMind

**An evaluation-driven research knowledge platform built incrementally from Dense RAG to Hybrid Retrieval and GraphRAG.**

GraphMind answers questions over AI/ML research papers with traceable evidence. Every retrieval or infrastructure upgrade is compared against a fixed, source-grounded evaluation dataset.

## Current implementation

- Local PDF ingestion with page provenance and bounded file/page/text sizes.
- Local BGE-base embeddings through FastEmbed.
- Dense exact-cosine retrieval using PostgreSQL/pgvector.
- Hybrid retrieval using pgvector + PostgreSQL full-text search + exact identifier matching, fused by Reciprocal Rank Fusion (RRF).
- Grounded answer generation through LiteLLM with configurable provider/model.
- Structural citation-marker validation.
- DeepEval evaluation harness using contextual relevancy, faithfulness and answer relevancy. The evaluation harness uses the Google GenAI SDK directly for its Gemini judge, independently of the backend LiteLLM environment.

The golden benchmark is intentionally empty until questions and citations are verified against the source PDFs. No retrieval or answer-quality results are claimed yet.

## Repository layout

```text
GRAPHMIND/
├── backend/
│   ├── app/
│   │   ├── api/routes/       # health, documents, search, answers
│   │   ├── core/              # configuration
│   │   ├── db/                # PostgreSQL pool and pgvector codec
│   │   ├── ingestion/         # PDF extraction and page-aware chunking
│   │   ├── embeddings/        # Local BGE embeddings
│   │   ├── retrieval/         # Dense and Hybrid RAG (RRF)
│   │   └── generation/        # LiteLLM grounded answer generation
│   ├── tests/
│   ├── Dockerfile
│   └── pyproject.toml
├── frontend/                  # Independent Next.js + TypeScript app
├── eval/
│   ├── golden_set.json        # Source-verified benchmark cases
│   ├── papers.json            # Candidate arXiv IDs to review
│   ├── schemas/
│   └── scripts/               # Dataset validation, retrieval and DeepEval
├── data/papers/               # Local PDFs; git-ignored
├── infra/postgres/init/
├── docs/
├── .github/workflows/ci.yml
├── docker-compose.yml
└── Makefile
```

## Local setup

Requirements: Docker with Compose, Git, Python 3.11+ and Node.js 22+ for host-side evaluation.

```bash
git pull origin main
cp .env.example .env
# Set LLM_MODEL, DEEPEVAL_JUDGE_MODEL and provider API keys in .env.
docker compose up --build -d
docker compose ps
```

Services:
- Frontend: http://localhost:3001
- FastAPI: http://localhost:8000/docs
- PostgreSQL: localhost:55433

The first embedding request downloads BGE-base into a persistent Docker volume. PDF uploads are limited to 20 MiB; encrypted and scanned PDFs are unsupported.

## Separate Python environments

Backend and evaluation dependencies are intentionally isolated. LiteLLM is installed only in the backend environment. The DeepEval runner uses Gemini directly, avoiding a Click version conflict between DeepEval and LiteLLM/Hugging Face Hub.

Backend:

```bash
python3 -m venv ~/.venvs/graphmind-backend
source ~/.venvs/graphmind-backend/bin/activate
python -m pip install -e "./backend[dev]"
python -m pip check
```

Evaluation:

```bash
python3 -m venv ~/.venvs/graphmind-eval
source ~/.venvs/graphmind-eval/bin/activate
python -m pip install -r eval/requirements.txt
python -m pip check
```

## Ingest papers

Download candidate papers (the manifest is a candidate list, not a verified corpus):

```bash
python eval/scripts/download_candidate_papers.py
```

Review each downloaded PDF under `data/papers/`, then upload through Swagger at `/docs` using `POST /v1/documents/upload`.

## Retrieval and answer endpoints

- `POST /v1/search/dense`: dense exact-cosine baseline.
- `POST /v1/search/hybrid`: dense + PostgreSQL FTS + exact identifier retrieval, fused with RRF.
- `POST /v1/answers`: Dense or Hybrid retrieval followed by grounded answer generation through LiteLLM.

Example answer request:

```json
{
  "question": "What rank values were tested in LoRA?",
  "retrieval_mode": "hybrid",
  "top_k": 5,
  "candidate_k": 20
}
```

## Evaluation

First curate the 30 source-grounded questions in `eval/golden_set.json`. Then run retrieval comparison from the evaluation environment:

```bash
python eval/scripts/compare_retrieval.py --mode both
```

Run DeepEval answer-quality evaluation (default five development cases to control judge usage):

```bash
python eval/scripts/evaluate_answers.py --retrieval hybrid --split development --max-cases 5
```

Set `GEMINI_API_KEY` and a plain Gemini model ID in `DEEPEVAL_JUDGE_MODEL` in the repository `.env`. The evaluator measures contextual relevancy, faithfulness and answer relevancy. It records judge token usage; judge cost remains null until a verified price table is configured. Answer-generation cost is recorded only when LiteLLM has model-pricing metadata. Do not use held-out cases for tuning.

## Measurement policy

Every experiment records dataset version, corpus fingerprint, embedding model, retrieval configuration and Git commit. Compare Dense, Hybrid and later GraphRAG using identical questions and corpus snapshots. Never present targets as achieved results.

## Roadmap

1. Foundation and source-grounded golden evaluation set.
2. Dense RAG baseline.
3. Hybrid retrieval with RRF and DeepEval answer evaluation.
4. Neo4j GraphRAG for demonstrated multi-hop gaps.
5. Multi-provider routing, guardrails, caching and cost governance.
6. Evaluation UI, observability and deployment.

See [docs/architecture.md](docs/architecture.md) and [docs/roadmap.md](docs/roadmap.md).

## License

MIT. See [LICENSE](LICENSE).
