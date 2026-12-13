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
Phase 4.1 adds synchronous grounded-answer generation. Phase 4.2's local API is
complete and has been manually verified. Bearer authentication now protects the
document and question endpoints. Backend deployment remains planned.

Phase 4.3 is complete for the current authentication scope. The project owner
reported that unauthenticated document and question requests returned HTTP 401
with a `WWW-Authenticate: Bearer` header. Three synthetic accounts were active.
Alice received the Project Orion budget of INR 47,80,000 with a citation to
`alice_private.txt`. Two subsequent requests returned HTTP 200 with abstention
and no citations or confidential budget information. Their attribution to Bob
and Charlie follows the reported test sequence. Manual malformed-token rejection
remains pending; automated token verification tests passed.

Deployment prerequisites include connection-level resource controls, secure
environment configuration and HTTPS.

## Local Docker execution

A Docker image contains the application and its dependencies. A container is a
running instance of that image. Local Python execution uses the virtual
environment, while the application container uses Python 3.14 and connects to
PostgreSQL at `postgres:5432` on the Compose network. Windows-host connections
continue to use `127.0.0.1:5433`. PostgreSQL data remains in the named volume.

From Git Bash, with Docker Desktop running, keep `POSTGRES_PASSWORD`,
`JWT_SECRET_KEY` and `GEMINI_API_KEY` private in the ignored `.env` file or
exported environment. The app profile must be selected explicitly. Compose
passes the JWT and Gemini values at runtime. Production startup requires both
values and valid explicit database settings. Development mode can start without
them, while readiness reports unavailable configuration.

```bash
docker compose up -d postgres
docker compose build app
docker compose exec -T postgres psql -U securerag -d securerag -c 'CREATE EXTENSION IF NOT EXISTS vector;'
docker compose --profile app run --rm --no-deps app python -m app.db.connection
docker compose --profile app up -d app
docker compose --profile app ps
curl http://127.0.0.1:8000/health
docker compose --profile app logs --tail 50 app
docker compose stop app
```

The vector command and initializer create missing objects without migrating
existing table definitions. The app waits for PostgreSQL's health check and binds
host port 8000 to localhost. Its health check reports application liveness only.
Stopping the app leaves PostgreSQL and its volume running. The image runs as a
non-root user with one Uvicorn worker and proxy headers disabled. Rate-limit
counters are process-local and reset when the app container restarts.

To run the app profile with production configuration, provide the existing
database password, JWT secret and Gemini key privately in `.env` or the
environment, then run:

```bash
APP_ENV=production docker compose --profile app up -d app
curl -i http://127.0.0.1:8000/health
curl -i http://127.0.0.1:8000/ready
```

Production startup validates local settings without contacting Gemini and disables
Swagger UI, ReDoc and OpenAPI. `/health` reports process liveness. `/ready`
validates essential settings and runs a database connectivity query with a
five-second deadline. Readiness does not verify Gemini availability, API-key
validity or complete database schema correctness.

Phase 4.3.1 adds tenant-scoped user storage and Argon2id password hashing.
Apply the additive users table to the existing local database in Git Bash:

```bash
source .venv/Scripts/activate
POSTGRES_PASSWORD="$(docker compose exec -T postgres printenv POSTGRES_PASSWORD)" \
  python -m app.db.connection
```

The initializer creates missing tables and indexes; it does not migrate existing
table definitions. No accounts are created automatically. Existing documents
owned by `local-user` in `local-tenant` are not automatically accessible to
new accounts. Use a fresh authenticated upload for multi-user verification.

Phase 4.3.2 provides standalone HS256 access-token creation and verification.
Tokens contain `sub`, `tenant_id`, `iat`, `exp`, `iss` and `aud`, with a
default lifetime of 30 minutes. JWT payloads are encoded and signed, so token
holders can read their contents. The protected endpoints check the verified
identity against the current active account on each request.

Generate and export a random signing secret privately in Git Bash:

```bash
export JWT_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
```

This sets the secret for the current shell. The secret must contain at least
32 UTF-8 bytes; length alone does not establish entropy. Generate a new value
with Python's `secrets` module and keep it private. Configuration also accepts
`JWT_ACCESS_TOKEN_EXPIRE_MINUTES`, `JWT_ISSUER` and `JWT_AUDIENCE`. Python
does not automatically load `.env`.

### Local account provisioning and login

With the users table initialized, the virtual environment active and
`POSTGRES_PASSWORD` set privately, provision a synthetic account from a private
interactive terminal:

```bash
python -m scripts.create_user --tenant-id synthetic-tenant --username synthetic-user
```

The command prompts for a password and confirmation without echoing them.
New passwords require at least 12 characters and at most 1,024 UTF-8 bytes.
Set a private `JWT_SECRET_KEY` before starting the server.

`POST /auth/login` accepts JSON with `tenant_id`, `username` and `password`.
It returns `access_token` and `token_type` (`bearer`) for valid active
accounts. Missing accounts, wrong tenants or passwords, and disabled accounts
receive the same HTTP 401 response. Token responses include
`Cache-Control: no-store`. Dummy password verification reduces an obvious
timing difference.

The in-memory sliding-window limiter permits five login attempts per client IP,
five document requests per authenticated tenant/user and 15 question requests
per authenticated tenant/user, each per 60 seconds. Failed login attempts
count. Exceeding a limit returns HTTP 429 with `Retry-After`. The limiter holds
at most 10,000 identity-policy entries and denies new entries while all slots are
active. Expired entries are removed; active entries are not evicted.

Counters are local to each process and reset on restart. Multiple workers do not
share limits. The limiter uses the client address supplied by the ASGI server
and does not parse forwarded headers. For local Uvicorn, disable proxy headers
as shown below. Behind a proxy, configure the server to trust forwarded headers
only from explicitly trusted proxies. Slow connections, distributed traffic and
aggregate resource exhaustion remain risks.

`POST /documents` and `POST /questions` require a bearer token and an active
account. `GET /health` and `POST /auth/login` remain public. In Swagger UI,
log in via `POST /auth/login`, copy the access token, select **Authorize** and
enter the token. Use a fresh synthetic document for authenticated testing.
Missing or invalid credentials return HTTP 401 with `WWW-Authenticate: Bearer`.

## Local API

In Windows Git Bash, activate the existing virtual environment, install the
project, and start the local server:

```bash
source .venv/Scripts/activate
python -m pip install -e '.[dev]'
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Open Swagger UI at http://127.0.0.1:8000/docs and the OpenAPI document at
http://127.0.0.1:8000/openapi.json. `GET /health` returns `{"status":"ok"}`
for application liveness. This check does not establish PostgreSQL or Gemini
readiness. The API is for local development.

`POST /documents` accepts one TXT, Markdown or PDF file as multipart form data.
It ingests the file, embeds its chunks and persists the result transactionally.
It returns the document ID, original filename and chunk count. Uploads are owned
by the authenticated account in its tenant.
Keep the server bound to localhost and use synthetic or public documents.

For a manual synthetic upload, set `GEMINI_API_KEY` and `POSTGRES_PASSWORD`
privately in the server's environment before starting it. With the server running,
open Swagger UI, authorize with a bearer token, expand `POST /documents`, choose **Try it out**, select a
synthetic file and select **Execute**. Alternatively, from another Git Bash:

```bash
printf 'Synthetic policy: 20 days annual leave.\n' > synthetic-upload.txt
curl -X POST -H "Authorization: Bearer $SECURERAG_ACCESS_TOKEN" -F 'file=@synthetic-upload.txt' http://127.0.0.1:8000/documents
rm synthetic-upload.txt
```

Set `SECURERAG_ACCESS_TOKEN` privately before running the curl example. Pure
ASGI middleware checks HTTP bodies before request parsing. Login, questions and
other routes allow up to 16 KiB. Document uploads allow 11 MiB, including
1 MiB of multipart overhead above the 10 MiB file limit. The loader and upload
endpoint still enforce the 10 MiB file limit. Oversized bodies receive HTTP 413;
invalid or duplicate Content-Length headers receive HTTP 400.

The middleware reads incrementally and spools bodies larger than 64 KiB to
temporary storage before processing. Per-request limits do not address slow
connections, aggregate concurrent disk use or distributed denial-of-service
attacks. The API is unsuitable for public deployment.

`POST /questions` accepts JSON such as
`{"question":"How many days of annual paid leave are available?"}`. It uses
the authenticated identity and returns `answer`, `citations`
and `abstained`. Each citation contains its source ID, chunk ID, document ID,
filename and optional page number. Both an answer and an evidence-based
abstention return HTTP 200. Provider and database failures return error responses.

To test with a fresh authenticated synthetic upload, start the server with the private
Gemini and database credentials described above. In Swagger UI expand
`POST /questions`, select **Try it out**, enter the JSON question and select
**Execute**. In the project owner's live check, three questions about the
synthetic handbook returned cited answers covering 25 annual leave days,
12 sick leave days and an INR 15,000 learning allowance. An unrelated question
abstained, and an empty question returned a safe HTTP 422 response.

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
answers and abstention can vary. The project owner reports that the live
permission-aware generation, citation and abstention smoke test succeeded.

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
5. **Implemented:** PostgreSQL full-text search using `tsvector`, GIN indexing and
   `ts_rank`; RRF hybrid retrieval; and a synthetic retrieval evaluation harness.
6. **Planned:** Final integration testing, deployment improvements, documentation,
   an optional minimal frontend and interview preparation.

### Run the synthetic retrieval evaluation

With Docker PostgreSQL running and the virtual environment active, run from the
repository root in Git Bash. Enter the Gemini API key privately when prompted:

```bash
source .venv/Scripts/activate
read -rs -p 'Gemini API key: ' GEMINI_API_KEY; export GEMINI_API_KEY; echo
POSTGRES_PASSWORD="$(docker compose exec -T postgres printenv POSTGRES_PASSWORD)" \
  python -m scripts.evaluate_retrieval
```

The script makes live Gemini embedding and token-count requests for synthetic
documents and questions; it makes no generation requests. Check your API project's
current quota before running. The database user needs permission to create a
schema, and pgvector must already be installed. Fixtures are rolled back in a
transaction, without modifying existing documents or accounts.

The comparison table reports document-level Recall@5 and MRR@5 after deduplicating
documents in the original top five chunks, plus the number of unauthorized chunks
against explicit fixture allowlists. The one case with no authorized relevant
document contributes to leakage checks but not the quality averages. Higher recall
and MRR are better; any unauthorized result is a failure. This tiny synthetic set
is for learning, not a representative quality or security benchmark.

PostgreSQL `ts_rank` is a full-text ranking function, not BM25. The evaluation
reports Recall@5, MRR@5 and permission leakage on a small synthetic dataset;
latency measurement remains planned. No retrieval quality results are claimed yet. Swagger UI is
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
