# SecureRAG

SecureRAG is a permission-aware retrieval-augmented generation (RAG) backend built
as a student portfolio project. It ingests documents, finds relevant passages
using hybrid search, and answers questions with citations or an abstention when
the available evidence is insufficient. Functional development for the current
scope is complete; public deployment has not been completed.

## Core features

- Ingest TXT, Markdown and PDF documents with source metadata and fingerprints.
- Store document chunks and 768-dimensional embeddings in PostgreSQL and pgvector.
- Combine semantic vector search and PostgreSQL full-text search using reciprocal
  rank fusion (RRF); both searches enforce tenant and document read permissions.
- Recheck access before sending context to Gemini and validate citation identifiers
  against application-controlled source metadata.
- Authenticate users with JWT access tokens and Argon2id password hashing.
- Compare retrieval methods with a small synthetic evaluation harness.

## Technology stack

Python 3.12–3.14, FastAPI and Pydantic; PostgreSQL 17, pgvector and built-in
full-text search; Google Gemini embedding and generation APIs; Psycopg; Docker
Compose; pytest and Ruff. The project has been developed with Python 3.14.3.

## Architecture

```mermaid
flowchart LR
    Client[Client / Swagger UI] --> API[FastAPI + JWT authentication]
    API --> Ingest[Load, preprocess and chunk]
    Ingest --> Embed[Gemini embeddings]
    Embed --> DB[(PostgreSQL + pgvector)]
    API --> Query[Question embedding]
    Query --> Search[Permission-aware vector + keyword search]
    DB --> Search
    Search --> RRF[Reciprocal rank fusion]
    RRF --> Recheck[Recheck permissions and build context]
    Recheck --> LLM[Gemini generation]
    LLM --> Answer[Validated answer and citations]
```

On upload, the application loads and chunks a document, creates embeddings and
persists the document, permissions and chunks transactionally. On a question, it
embeds the query, retrieves authorized chunks from both search methods, fuses the
rankings and rechecks access. The model receives bounded context; the application
validates its citation identifiers or returns an abstention when appropriate.
PostgreSQL `ts_rank` is a full-text ranking function, not BM25.

## Local setup

These commands target Windows Git Bash. Install Python 3.12–3.14 and Docker
Desktop with Docker Compose, then create and activate a virtual environment:

```bash
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -e '.[dev]'
```

Configure the following values privately in the shell. The database password must
match the password used when the Compose PostgreSQL volume was first initialized.
The JWT secret must be a high-entropy value of at least 32 UTF-8 bytes; keep it
stable between restarts if existing tokens should remain valid.

```bash
read -rs -p 'PostgreSQL password: ' POSTGRES_PASSWORD; export POSTGRES_PASSWORD; echo
read -rs -p 'Gemini API key: ' GEMINI_API_KEY; export GEMINI_API_KEY; echo
export JWT_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
```

See [.env.example](.env.example) for all settings. Docker Compose can read an
ignored `.env` file, but Python does **not** load it automatically: export the
settings in the shell running Python. Do not commit credentials.

| Variable | Purpose | Local default |
| --- | --- | --- |
| `POSTGRES_PASSWORD` | Database password | Required for database access |
| `GEMINI_API_KEY` | Gemini Developer API key | Required for embeddings and generation |
| `JWT_SECRET_KEY` | JWT signing secret | Required for authentication |
| `POSTGRES_HOST`, `POSTGRES_PORT` | Database address | `127.0.0.1`, `5433` |
| `POSTGRES_DB`, `POSTGRES_USER` | Database and user | `securerag`, `securerag` |
| `GENERATION_MODEL` | Configurable Gemini generation model | `gemini-3.1-flash-lite` |
| `RETRIEVAL_TOP_K` | Final chunks supplied to generation | `5` |

Start PostgreSQL, enable pgvector and initialize the schema:

```bash
docker compose up -d postgres
docker compose exec -T postgres psql -U securerag -d securerag -c 'CREATE EXTENSION IF NOT EXISTS vector;'
python -m app.db.connection
```

Wait for PostgreSQL to become healthy if it is still starting. The initializer
creates missing objects but does not migrate existing tables. The database is
bound to localhost on port 5433 and uses a persistent Docker volume.

Create a synthetic account once from a private interactive terminal; the command
prompts for a password without echoing it:

```bash
python -m scripts.create_user --tenant-id synthetic-tenant --username synthetic-user
```

Start the API in the same configured shell:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Open [Swagger UI](http://127.0.0.1:8000/docs) or the
[OpenAPI specification](http://127.0.0.1:8000/openapi.json). Docker application
execution is also available through `docker compose --profile app up -d --build`;
see [Architecture](docs/ARCHITECTURE.md) for container and readiness details.

## API usage

Use `POST /auth/login` in Swagger UI with the account's `tenant_id`, `username`
and password. Copy the returned access token into **Authorize**. Upload a
synthetic TXT, Markdown or PDF with `POST /documents`, then call
`POST /questions` with:

```json
{"question": "How many days of annual leave are available?"}
```

The response contains `answer`, `citations` and `abstained`. A valid abstention
returns HTTP 200 with an empty citation list; provider or database failures return
an error response. The following examples use a token entered privately in a
second Git Bash shell and an existing synthetic file:

```bash
curl http://127.0.0.1:8000/health
read -rs -p 'Access token: ' SECURERAG_ACCESS_TOKEN; export SECURERAG_ACCESS_TOKEN; echo
curl -X POST -H "Authorization: Bearer $SECURERAG_ACCESS_TOKEN" \
  -F 'file=@synthetic.txt' http://127.0.0.1:8000/documents
curl -X POST -H "Authorization: Bearer $SECURERAG_ACCESS_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"question":"How many days of annual leave are available?"}' \
  http://127.0.0.1:8000/questions
```

`GET /health` reports application liveness; it does not prove that PostgreSQL or
Gemini is ready. `GET /ready` checks configuration and PostgreSQL connectivity,
but does not verify Gemini availability or the complete database schema.

## Tests and evaluation

```bash
python -m pytest -q
SECURERAG_DB_TESTS=1 python -m pytest tests/test_db_integration.py -v
python -m ruff check .
python -m ruff format --check .
git diff --check
```

The integration tests require the local database and `POSTGRES_PASSWORD`; they use
isolated synthetic schemas. The latest reported verification was **405 offline
tests passed** and **10 PostgreSQL integration tests passed**.

To repeat the retrieval evaluation with the configured database and Gemini key:

```bash
python -m scripts.evaluate_retrieval
```

This makes live Gemini embedding and token-count requests, but no generation
requests. Check your API project's current quota first. The database user needs
schema-creation permission. The evaluation's synthetic schema is rolled back;
existing accounts and documents are not modified.

The following results were reported from an evaluation of **13 synthetic
questions and 11 documents**:

| Method | Recall@5 | MRR@5 | Unauthorized chunks |
| --- | ---: | ---: | ---: |
| Vector | 1.000 | 1.000 | 0 |
| Keyword | 0.500 | 0.500 | 0 |
| Hybrid | 1.000 | 1.000 | 0 |

Document IDs are deduplicated in ranking order within the original top five
chunks. Quality averages exclude questions with no authorized relevant document;
those questions still contribute to the permission-leakage check. Vector and
hybrid tied on this dataset. Its small, synthetic nature makes these illustrative
results, not a general performance or security guarantee.

## Known limitations

- Public deployment has not been completed; HTTPS, secure environment management
  and connection-level operational controls are still required.
- The in-memory rate limiter is per process and resets on restart; it does not
  provide distributed denial-of-service protection.
- Use synthetic or public data while security is incomplete. Verify the provider's
  data-handling policies before processing sensitive documents.
- Citation validation checks source identifiers, not factual correctness or
  precise claim-level support. Generated answers can still be wrong.
- PDF extraction has no OCR, and character-based chunks do not guarantee model
  token limits. The API currently creates owner-only uploads; its authenticated
  identity does not yet load roles for role-based sharing.
- The evaluation is small and synthetic and does not measure latency. Model
  availability and API quotas may change; Gemini calls require credentials.

See [Architecture](docs/ARCHITECTURE.md) for technical details and
[Progress](docs/PROGRESS.md) for verification history.
