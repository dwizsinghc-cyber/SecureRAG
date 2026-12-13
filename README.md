# SecureRAG

SecureRAG is a student portfolio project for permission-aware retrieval-augmented
generation (RAG). V1 prioritizes learning, project ownership and early deployment
of a working backend. The initial deployed version is planned to use vector
retrieval; hybrid retrieval follows later.

## Current status

Phases 1 and 2 are complete. The repository implements document loading,
preprocessing, character-based chunking, structured fingerprints, standalone
permission models and read decisions, an in-memory ingestion pipeline, and chunk
output budgets. Phase 3 adds Gemini embeddings, transactional persistence and
exact vector retrieval scoped to a trusted user's tenant and document grants.
Phase 4.1 adds synchronous grounded-answer generation. Authentication and
backend deployment remain planned.

The generation workflow embeds a question, retrieves permitted chunks, rechecks
their current permissions and text, then sends bounded JSON evidence to Gemini.
It validates citation IDs and resolves them to database metadata. It abstains
without a generation call when no usable sources remain. Citation validation does
not establish factual correctness or semantic support. When a model supplies
valid structured citation IDs without inline markers, the application appends
markers at the end of the answer. Those markers provide answer-level attribution
and do not establish precise claim-level attribution.

The default generation model is `gemini-3.1-flash-lite`, configurable with
`GENERATION_MODEL`. Google lists structured output and free-tier text generation
for this model, subject to project availability and quotas. Google lists
May 7, 2027 as its shutdown date.

Set the settings in `.env.example` as environment variables. With Gemini and
PostgreSQL credentials set privately and the schema initialized, run this
synthetic live check from Git Bash:

```bash
POSTGRES_PASSWORD="$(docker compose exec -T postgres printenv POSTGRES_PASSWORD)" \
  python -m scripts.check_generation
```

The script sends synthetic data to Gemini, checks the submitted context for
private and cross-tenant markers, and removes its own inserted records. Model
answers and abstention can vary. Live generation verification is pending.

PostgreSQL persistence stores each ingestion snapshot and its chunk embeddings
in one transaction. A manual workflow connects ingestion, embeddings and search.
With PostgreSQL and its `vector` extension running, set `POSTGRES_PASSWORD` in
the process environment, then run `python -m app.db.connection` to initialize
missing tables and indexes. Python does not automatically load `.env`. Settings
default to `127.0.0.1:5433` and database/user `securerag`; see `.env.example`.
The initializer does not migrate existing tables.

Database integration tests are opt-in: with the same environment configured, set
`SECURERAG_DB_TESTS=1` and run `python -m pytest tests/test_db_integration.py -v`.
They create and remove isolated synthetic schemas in the configured database.

Automated embedding tests use mocks. The project owner reported
a successful live synthetic-data smoke test; its observed results are recorded in
[Development Progress](docs/PROGRESS.md).

## Gemini embeddings setup

Install project dependencies in the existing virtual environment, then set
`GEMINI_API_KEY` in the shell environment. The application does not automatically
load `.env`; `.env.example` documents optional configuration values. In Git Bash:

```bash
python -m pip install -e '.[dev]'
read -rs -p 'Gemini API key: ' GEMINI_API_KEY; export GEMINI_API_KEY; echo
python -m scripts.check_embeddings
```

On Windows PowerShell, use a securely obtained key in an environment variable
without posting it in chat, then run `.\.venv\Scripts\python.exe -m scripts.check_embeddings`.
Run this smoke test manually only with synthetic text. It reports observed scores,
not a guaranteed ranking.

Use a Gemini Developer API free-tier project with billing disabled to maintain the
zero-expenditure constraint. Free-tier quotas and availability can change; check
[Google's pricing](https://ai.google.dev/gemini-api/docs/pricing) and account tier
before running. The free tier may use submitted content to improve products.
Use synthetic/public data and verify data-handling terms before sensitive content.
The service makes a token-count request per text and synchronous embedding batches
of up to 32 by default; requests can fail when free-tier quotas are exhausted.

### Manual ingestion-to-retrieval smoke test

From the repository root in the active virtual environment, use the local
database with the Phase 3.4 schema initialized. Set `GEMINI_API_KEY` and
`POSTGRES_PASSWORD` privately in the shell environment. In Git Bash, if the
password is only in the ignored Compose environment, the first command reads
it from the local container for this run:

```bash
POSTGRES_PASSWORD="$(docker compose exec -T postgres printenv POSTGRES_PASSWORD)" \
  python -m scripts.check_vector_retrieval
```

The script embeds two synthetic files and a query with Gemini, persists both
documents, and checks the results for two owners in a unique demo tenant. One
file contains the exact question. Only its owner may retrieve it. The script
removes its inserted documents on exit. With both credentials already exported,
run `python -m scripts.check_vector_retrieval` directly.

## V1 roadmap

1. **Complete:** Engineering foundations.
2. **Complete:** Document ingestion, chunking, fingerprinting, permissions and
   resource hardening.
3. **Implemented:** Hosted embeddings, PostgreSQL, pgvector, transactions and
   permission-aware vector retrieval.
4. **Planned:** Hosted LLM generation, citations, abstention, FastAPI, JWT and
   early deployment of the vector-based backend.
5. **Planned:** PostgreSQL full-text search using `tsvector`, GIN indexing and
   `ts_rank`; RRF hybrid retrieval; and lightweight automated evaluation.
6. **Planned:** Final integration testing, deployment improvements, documentation,
   an optional minimal frontend and interview preparation.

PostgreSQL `ts_rank` is a full-text ranking function, not BM25. Planned evaluation
uses a small manually labelled dataset and measures Recall@K, MRR, latency and
permission leakage. No performance results are claimed yet. Swagger UI is
sufficient for the initial demo; a frontend is optional.

The target remaining engineering and learning budget is approximately 40–60
hours with a four-week scope cap. This is a planning estimate, not a guarantee.

## Planned architecture and security

Use simple, replaceable hosted embedding and LLM API integrations, with PostgreSQL
and pgvector for persistent storage and semantic retrieval. Neon is preferred for
managed PostgreSQL and Render for web hosting, subject to verification of current
limits. Planned authentication uses JWT access tokens and established secure
password-hashing libraries.

Vector search enforces tenant and document permissions in SQL before the result
limit. Generation rechecks the database before assembling context.
Use synthetic or public documents while security
is incomplete, and verify external API data-handling policies before processing
sensitive documents.

V1 excludes cross-encoder reranking, custom HNSW, custom BM25, Redis, job queues,
asynchronous ingestion, microservices, Kubernetes, advanced evaluation platforms,
model training and elaborate frontend development.

## Learning workflow

ChatGPT teaches core concepts before implementation. The project owner personally
implements or attempts cosine similarity, permission-filtered SQL retrieval, RRF
and core evaluation metrics. Codex assists with integration, infrastructure,
boilerplate, tests and documentation. Tests prioritize security, correctness and
integration rather than exhaustive coverage of minor helpers. Going forward,
prioritize working end-to-end functionality over defensive boilerplate; retain
existing tests and add only meaningful ones.

## Running tests

With the project's development dependencies installed, run:

```text
python -m pytest -v
```

## Documentation

- [Development Progress](docs/PROGRESS.md)
- [Architecture](docs/ARCHITECTURE.md)
