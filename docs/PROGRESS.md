
# SecureRAG — Development Progress

## V1 Roadmap and Learning Plan

Phases 1 and 2 are complete. Phase 2 delivers ingestion, chunking,
fingerprinting, standalone permission models and resource hardening; it does not
deliver application-wide authorization or persistent storage.

- Phase 3 (implemented): Hosted embeddings, PostgreSQL, pgvector, transactions and
  permission-aware vector retrieval.
- Phase 4 (implemented locally): Hosted LLM generation, citations, abstention,
  FastAPI and JWT. Public deployment remains outstanding.
- Phase 5 (implemented): PostgreSQL full-text search using `tsvector`, GIN and
  `ts_rank`, RRF hybrid retrieval and lightweight retrieval evaluation.
- Phase 6 (planned): Final integration testing, deployment improvements,
  documentation, an optional minimal frontend and interview preparation.

The implementation uses hosted APIs and established password hashing for
authentication. PostgreSQL full-text
ranking is not BM25. Prefer Neon and Render for managed PostgreSQL and web hosting,
subject to checking current limits. Swagger UI is enough for the first demo.
The manually labelled synthetic dataset measures Recall@5, MRR@5 and permission
leakage; latency has not been measured.

Retain tenant isolation and enforce permissions before retrieval results reach
the LLM, with a recheck before context assembly. Continue using synthetic or
public documents while security is incomplete, and verify external API
data-handling policies before processing sensitive documents.

ChatGPT teaches concepts first. The project owner personally implements or
attempts cosine similarity, permission-filtered SQL retrieval, RRF and core
evaluation metrics; Codex assists with integration, infrastructure, boilerplate,
tests and documentation. Prioritize meaningful security, correctness and
integration tests rather than exhaustive tests of minor helpers.

The remaining engineering and learning target is approximately 40–60 hours with
a four-week scope cap. This is a planning estimate, not a guarantee. V1 excludes
cross-encoder reranking, custom HNSW, custom BM25, Redis, job queues, asynchronous
ingestion, microservices, Kubernetes, advanced evaluation platforms, model
training and elaborate frontend development.

The phase entries below preserve the status and verification history recorded at
the time of each milestone; historical pending notes are not current status.

### Phase 5.3 — Retrieval evaluation harness

Implemented a synthetic 13-question comparison of vector, keyword and hybrid
retrieval, reporting document-level Recall@5, MRR@5 and unauthorized chunk counts
against independent fixture allowlists. An isolated transaction-scoped schema is
rolled back after each run. Gemini supplies embeddings only; generation is not used.
The owner reported the following live-embedding evaluation results:

| Method | Recall@5 | MRR@5 | Unauthorized chunks |
| --- | ---: | ---: | ---: |
| Vector | 1.000 | 1.000 | 0 |
| Keyword | 0.500 | 0.500 | 0 |
| Hybrid | 1.000 | 1.000 | 0 |

The dataset contains 13 synthetic questions and 11 documents. Quality averages
exclude cases with no authorized relevant documents; leakage checks include them.
Vector and hybrid tied on this small dataset. These results do not establish
general retrieval quality or comprehensive security.
The offline suite passed 405 tests with 10 database tests skipped. All 10
PostgreSQL integration tests passed, including a synthetic-embedding harness run
that verified rollback and zero fixture permission leaks. Ruff checks passed.

### Phase 5.2 — Hybrid retrieval

The question-answering pipeline now combines permission-aware vector and keyword
results with reciprocal rank fusion, using a fixed constant of 60. It preserves the
authorization recheck, bounded context, citation validation and abstention behavior.
Individual retrieval methods remain available. Automated evaluation remains planned.
The offline suite passed 402 tests with 9 database tests skipped; all 9 opt-in
PostgreSQL integration tests passed. Ruff lint and formatting checks passed.

### Phase 5.1 — PostgreSQL keyword search

Implemented permission-aware English full-text search with `plainto_tsquery`,
`to_tsvector`, `@@`, `ts_rank` and a GIN expression index. Keyword and vector
search share the same SQL read policy. Keyword results carry a separate rank;
hybrid retrieval remains planned.

The offline suite passed 399 tests with 9 opt-in database tests skipped. All 9
PostgreSQL integration tests passed, including ranking and tenant/grant isolation
with synthetic documents. Ruff lint and formatting passed. The additive schema
initializer ran successfully on the local database and the GIN index was verified.

### Phase 4.4.4 — Production configuration and readiness

Production lifespan startup validates JWT, Gemini and explicit PostgreSQL
configuration and resource-limit constants. Production documentation endpoints
are disabled. The public readiness endpoint checks settings and database
connectivity with a five-second deadline. It does not check Gemini availability,
API-key validity or complete database schema correctness.

Psycopg's asynchronous connection check initially failed on Windows' default
Proactor event loop. The readiness check now uses a selector event loop in a
worker thread on Windows. The subsequent read-only PostgreSQL readiness test
passed. Live Gemini requests were not made.

The offline suite passed 398 tests with 8 opt-in database tests skipped. All 8
PostgreSQL integration tests passed. Ruff lint, formatting and pip check passed.
The application image built successfully. A disposable production-mode container
using synthetic JWT and Gemini values returned HTTP 200 for ASGI liveness and
database readiness and HTTP 404 for Swagger UI. Container pip check and Compose
configuration validation passed. The persistent application service was not
started.

### Phase 4.4.3 — Local application container

Built the app image using Python 3.14 slim and added an opt-in Compose app
service alongside the existing PostgreSQL service and volume. Disposable
containers reported Python 3.14.11, UID 10001, writable temporary storage,
successful application imports and no broken pip requirements. A one-off
container connected to PostgreSQL and returned 1 for `SELECT 1`. An in-container
ASGI health request returned HTTP 200. Compose configuration validation passed.

The app service itself was not started because a JWT secret was unavailable in
the current environment. A network HTTP health check against that service remains
pending. The offline suite passed 387 tests with 7 database tests skipped, and
all 7 opt-in PostgreSQL integration tests passed. Ruff lint, formatting and pip
check passed.

### Phase 4.4.2 — Process-local rate limiting

Implemented locked, in-memory sliding windows for login by ASGI client IP and
document and question requests by authenticated tenant/user. Limits are 5, 5
and 15 requests per 60 seconds, respectively. The limiter tracks at most 10,000
active identity-policy entries and rejects new entries while full. It returns
HTTP 429 with Retry-After. Counters are per process and reset on restart.
Trusted proxy configuration, connection-level controls and protection against
distributed traffic remain deployment concerns.

The offline suite passed 387 tests with 7 opt-in database tests skipped. All 7
PostgreSQL integration tests passed. Ruff lint, formatting and pip check passed.
Manual rate-limit verification remains pending.

### Phase 4.4.1 — HTTP request-size protection

Added pure ASGI middleware that validates Content-Length, counts incoming body
bytes and spools bounded requests before application parsing. Login, questions
and default requests are limited to 16 KiB; document uploads are limited to
11 MiB including multipart overhead. The existing 10 MiB per-file limit remains.
Malformed or duplicate Content-Length headers and length mismatches receive
HTTP 400; oversized requests receive HTTP 413. Slow connections, concurrent
temporary storage and distributed traffic remain operational limitations.

The offline suite passed 380 tests with 7 opt-in database tests skipped. All 7
PostgreSQL integration tests passed. Ruff lint, formatting and pip check passed.
Manual HTTP verification remains pending.

### Phase 4.3 — Authentication complete

The project owner reported three active synthetic accounts. Unauthenticated
document and question requests returned HTTP 401 with
`WWW-Authenticate: Bearer`. Alice retrieved the Project Orion budget of
INR 47,80,000 with a citation to `alice_private.txt`. Two subsequent
authenticated requests for the same question returned HTTP 200 with
`abstained=true` and empty citations. Neither response contained confidential
budget information. Attribution of those two requests to Bob and Charlie is
based on the reported test sequence.

Manual malformed-token rejection remains pending. Automated token verification
tests passed. The latest reported verification was 371 offline tests passed,
7 PostgreSQL integration tests passed, and Ruff lint, formatting, pip check and
`git diff --check` passed.

At the time, deployment prerequisites included login rate limiting, HTTP
request-size protection, secure environment configuration and HTTPS.

### Phase 4.3.4 — Authenticated endpoint protection

`POST /documents` and `POST /questions` require a verified bearer token and
a matching active account on every request. The development identity dependency
was removed. Health and login remain public. Roles are empty until trusted role
storage is implemented. Existing development-owned documents are not
automatically assigned to authenticated users.

The offline suite passed 371 tests with 7 opt-in database tests skipped. All 7
PostgreSQL integration tests passed in isolated schemas, including rejection
after account deactivation. Ruff lint, formatting and pip check passed. The
project owner subsequently reported the live checks described above.

### Phase 4.3.3 — Login and local account provisioning

Implemented `POST /auth/login` with generic credential failures, active-account
checks and bearer tokens based on stored tenant and user IDs. The administrative
script reads and confirms passwords interactively. Login rate limiting and
JWT protection for document and question endpoints remain future work.

The offline suite passed 366 tests with 7 database tests skipped. All 7 opt-in
PostgreSQL tests passed in isolated schemas, including login with a persisted
synthetic account. Ruff lint, formatting and pip check passed. No application
account was created.

### Phase 4.3.2 — Access tokens

Implemented standalone HS256 creation and verification with required identity,
time, issuer and audience claims. Secret and token configuration are checked
when token functions are used. Verification does not establish account status.
The API still uses the development identity.

PyJWT 2.15.1 installed on Python 3.14.3. The offline suite passed 361 tests
with 6 opt-in database tests skipped; all 6 PostgreSQL integration tests passed.
Ruff lint, formatting and pip check passed.

### Phase 4.3.1 — User storage and password hashing

Implemented an additive `users` table, tenant-scoped account repository and
pwdlib Argon2id hashing. Existing document ownership and the development identity
remain unchanged. Login, JWTs and authenticated API access are future work.
The initializer adds the users table without changing existing table definitions.

On Python 3.14.3, pwdlib 0.4.2, argon2-cffi 25.1.0 and
argon2-cffi-bindings 26.2.0 installed. The offline suite passed 349 tests and
skipped 6 database tests; all 6 opt-in PostgreSQL tests passed in isolated
schemas. Ruff lint, formatting and pip check passed. The project owner subsequently
reported that the application database was initialized with the users table.

### Phase 4.2 — Local API complete

The project owner reported successful live HTTP verification using a synthetic
handbook. Health returned HTTP 200, Swagger UI and OpenAPI worked, and document
upload returned HTTP 201 for `api_handbook.txt` with one chunk. Three questions
returned HTTP 200, `abstained=false` and valid handbook citations. The answers
covered 25 annual leave days, INR 15,000 in yearly learning allowance, and
25 annual leave days together with 12 sick leave days. An unrelated Neptune
question returned HTTP 200 with no citations and `abstained=true`. An empty
question returned HTTP 422 with a safe validation error.

The latest reported automated verification was 343 offline tests passed,
5 PostgreSQL integration tests passed, and Ruff lint, formatting and pip check
passed. Authentication and complete HTTP request-size protection remain
outstanding. The fixed development identity is intended for local use.

### Phase 4.2.3 — Local question-answering endpoint

Implemented `POST /questions` with configured question validation, the existing
development identity and the existing retrieval and generation pipeline. The API
returns trusted citation metadata and distinguishes successful abstention from
dependency errors. The project owner subsequently verified the endpoint live.

The offline suite passed 343 tests with 5 opt-in database tests skipped. All 5
PostgreSQL integration tests passed. Ruff lint and formatting and pip check
passed. API tests mock providers; they do not establish live Gemini behavior.

### Phase 4.2.2 — Local document upload

Implemented multipart document upload with a fixed development-only identity,
filename validation, bounded temporary file copying, existing ingestion and
embedding services, and transactional persistence. The client receives document
ID, filename and chunk count. Multipart parsing precedes the file-size check.
The temporary identity is not authentication and the endpoint is local only.

On Python 3.14.3, python-multipart 0.0.34 installed. The offline suite passed
334 tests and skipped 5 opt-in database tests; all 5 PostgreSQL integration
tests passed. Ruff lint, formatting and pip check passed. API tests use synthetic
documents and mocked embedding and database dependencies. The project owner
subsequently reported a successful live HTTP 201 upload of a synthetic handbook.

### Phase 4.2.1 — Local FastAPI foundation

Implemented a local FastAPI application, a Pydantic liveness response and
automatic OpenAPI and Swagger UI documentation. Health checks do not connect
to PostgreSQL or Gemini and do not establish dependency readiness. API
authentication, document and question-answering endpoints remain planned.

On Python 3.14.3, the offline suite passed 323 tests with 5 opt-in database
tests skipped. Ruff lint and formatting, pip check and git diff check passed.
Editable installation required package discovery to explicitly include the
application and scripts, because the existing `sample_data/` directory was
otherwise discovered as a top-level package.

### Phase 4.1 — Grounded answer generation

Implemented synchronous Gemini generation with a current database authorization
recheck, bounded context, validated source IDs and abstention. The project owner
observed structured generation with Gemini 3.1 Flash-Lite and an authorized
synthetic source, but response validation rejected the answer because it omitted
inline markers. The configurable default is now Gemini 3.1 Flash-Lite. Google
documents structured output and a free tier, subject to account availability and
quotas, and lists May 7, 2027 as its shutdown date. The complete live smoke test
was subsequently reported successful by the project owner, including
permission-aware generation, citations and abstention.

After the correction, the offline suite passed 321 tests with 5 opt-in tests
skipped, and all 5 PostgreSQL integration tests passed. Ruff lint, formatting
and `git diff --check` passed.

On 2026-12-13, the offline suite passed 319 tests with 5 database tests skipped.
All 5 opt-in PostgreSQL integration tests passed, including a current-text and
grant-revocation recheck. Ruff lint and formatting checks passed. Mocked tests do
not prove prompt-injection resistance or factual grounding.

### Phase 3.5 — Permission-aware exact vector retrieval

Implemented the supplied SQL policy and the manual ingestion-to-retrieval
workflow. Tenant, owner, user grant and role grant checks run in the same
statement as cosine ranking. An empty role list still permits owner and explicit
user access. Equal distances are ordered by chunk ID. Queries and repository
writes share the same checks for finite, nonzero, 768-dimensional cosine inputs.

On 2026-12-13, four opt-in integration tests passed in 1.39 seconds against
PostgreSQL 17.12 and pgvector 1.0.0. Two denied documents had similarity 1.
The reader's top two were the owned and user-shared chunks, both scoring 0.6.
The larger result set included the role-granted document, and an ungranted
reader received no results. The offline suite passed 316 tests and skipped the
four opt-in cases. Ruff import ordering, lint and format checks passed.

The smoke script also passed locally using synthetic vectors in place of Gemini.
The synthetic reader retrieved only `handbook.txt` and the manager retrieved
the exact-question policy. The live Gemini workflow awaits a private manual run
using the command in README.md.

### Phase 3.4: PostgreSQL persistence

Status: Schema, connectivity and transactional persistence implemented;
permission-aware retrieval and pipeline integration remain pending.

- Psycopg 3.3.10 binary installed on Python 3.14.3; settings use environment
  variables and hide the database password from representations. Python does not
  automatically read `.env`.
- Documents, source segments, user/role grants and 768-dimensional chunk vectors
  use relational keys and constraints. Persistence validates relationships and
  fingerprint consistency, and writes the complete snapshot atomically.
- The schema initializer is repeatable and non-destructive, not a migration tool;
  existing schemas are not automatically altered or validated.
- Three opt-in integration tests passed against local PostgreSQL, checking fresh
  connection reads, repeatable initialization, rollback after a duplicate chunk
  ID, foreign key enforcement and invalid snapshots. They use and remove only
  isolated synthetic test schemas.
- On 2026-12-13, the default suite reported 315 passed and 3 opt-in tests
  skipped in 2.72 seconds. Ruff lint and formatting checks, `pip check` and
  `git diff --check` passed.

### Phase 3.3: Local PostgreSQL and pgvector

Status: Local PostgreSQL and pgvector setup completed; application integration pending.

- Docker Desktop Engine 29.10.1 and Docker Compose 5.8.1 responded outside the
  sandbox. The requested `pgvector/pgvector:pg17` image was downloaded and the
  Compose configuration passed `docker compose config --quiet` with a temporary
  non-secret placeholder. `.env` is ignored by Git.
- The configured database is `securerag` with user `securerag`, a private
  `POSTGRES_PASSWORD`, port `127.0.0.1:5433` and a named data volume.
- Host port 5432 was already occupied by a separate PostgreSQL process; port
  5433 was available and is bound to loopback for the SecureRAG container. The
  existing process was not stopped or changed.
- On 2026-12-13, the container started healthy and `pg_isready` reported it was
  accepting connections. PostgreSQL reported 17.12 and the enabled `vector`
  extension reported 1.0.0.
- A temporary table compared vectors `[1,0,0]`, `[0,1,0]` and `[-1,0,0]`
  against `[1,0,0]`; observed cosine similarities were 1, 0 and -1, respectively.
- No application schema, Python database dependency or retrieval integration
  has been added. Existing data and unrelated services were not changed.
- On 2026-12-13, pytest reported 315 passed in 3.94 seconds; Ruff lint,
  formatting and `git diff --check` passed.

### Phase 3.2: Gemini embeddings

Status: Completed as a standalone embedding service; integration remains planned.

Standalone service implemented with the official Google Gen AI SDK; ingestion
integration, persistence and retrieval remain pending. It requests 768-dimensional
normalized vectors, uses retrieval-specific document/query task types, batches
documents and validates per-input token counts and provider responses. Automated
tests use mocks. Use a free-tier project
without billing and synthetic/public text. Free-tier quotas and data policies must
be checked before use. See README.md for the manual smoke-test command.
- The 3.9.0 SDK and its resolved dependencies installed on Python 3.14.3.
- On 2026-12-11, 315 tests passed in 2.63 seconds. Ruff lint and format checks,
  `pip check`, and `git diff --check` passed.
- The project owner reported a successful live synthetic-data smoke test using
  `gemini-embedding-001`: 768 dimensions, query magnitude 1.000000 and document
  magnitudes 1.000000, 1.000000 and 1.000000. For the query “How many holidays
  can I take from work?”, the observed cosine-similarity ranking was:
  1. 0.670046 — Employees receive 20 days of annual paid leave.
  2. 0.660573 — Staff members can request vacation time.
  3. 0.542419 — Database backups are performed every night.
  This single observed ranking is not a benchmark or guarantee.

## Phase 1: Engineering Foundations

Status: Completed implementation and testing

### Completed

- LLM and RAG fundamentals
- Python virtual environment setup
- Git and GitHub repository setup
- Modular Python package structure
- Document and Chunk domain models
- UUID-based identifiers
- Environment-based configuration
- Configuration validation
- Application logging
- Custom exception hierarchy
- Automated unit testing with pytest

### Verified Environment

- Operating system: Windows 11
- Python: 3.14.3
- pytest: 9.2.0
- Git: 2.54.0
- Docker: 29.7.2

### Test Results

- Date: 2026-12-10
- Total tests: 15
- Passed: 15
- Failed: 0
- Execution time: 0.22 seconds

### Known Limitations

- Automatic .env file loading is pending.
- Document permission metadata is pending.
- No database integration yet.
- No document ingestion pipeline yet.
- No embedding or retrieval functionality yet.
- Dependency locking and CI are pending.
- AI library compatibility with Python 3.14
  remains to be verified.


## Phase 2: Document Ingestion

Status: Completed for the V1 Phase 2 scope; later integration and enforcement remain planned.

### Completed

- Extended Document and Chunk domain models
- Added DocumentSegment representation
- Added content type metadata
- Added source page tracking
- Added segment index tracking
- Added basic metadata validation
- Added automated domain model tests
- Configured Ruff linting and formatting
- Implemented document file validation
- Implemented UTF-8 plain text loading
- Implemented Markdown loading
- Implemented PDF text extraction using PyMuPDF
- Preserved original PDF page numbers
- Added file size and PDF processing limits
- Added document loader automated tests
- Added PyMuPDF runtime dependency
- Normalized platform-specific line endings
- Added cross-platform newline regression tests

### Test Results

- Date: 2026-12-10
- Total tests: 27
- Passed: 27
- Failed: 0
- Execution time: 0.16 seconds
- Ruff linting: Passed
- Ruff formatting: Passed

### Remaining Components

- Persistent, permission-scoped duplicate detection and authorization enforcement
- Trusted document policy storage and authentication
- Persistence and retrieval integration

### Known Limitations

- Scanned and password-protected PDFs are unsupported.
- Application-wide permission enforcement is not implemented.
- Cross-object metadata consistency checks are pending.

### Phase 2.2: Document Loaders — Verification

Status: Completed

- TXT, Markdown and text-based PDF loaders validate input and preserve source metadata.
- UTF-8 text file line endings are normalized to LF; regression tests cover LF, CRLF and CR.
- On 2026-12-10, pytest collected 51 tests: 51 passed in 1.21 seconds.
- Ruff import ordering, linting and formatting checks passed; 17 files were already formatted.
- Manual sample ingestion confirmed normalized newlines, one segment and a matching parent document ID.

### Phase 2.3: Text Preprocessing

Status: Standalone component completed; pipeline integration pending.

- Added NFC and newline normalization while preserving structured whitespace.
- Added independent document and segment copies with identity and metadata preserved.
- Segments are authoritative when present and are joined with two newlines; empty content and mismatched parent IDs are rejected.
- On 2026-12-10, pytest collected 65 tests: 65 passed in 1.27 seconds.
- Ruff import ordering, linting and formatting checks passed.
- Preprocessing does not perform OCR, chunking, permission enforcement or pipeline integration.

### Phase 2.5: Chunking Algorithms

Status: Implemented; pipeline integration pending.

- Added dependency-free fixed-size and sliding-window character chunking.
- Added recursive chunking with paragraph, newline, space and character-fallback
  separator priority.
- Recursive overlap is reduced when necessary to fit the next piece; fixed
  window overlap remains exact.
- Added document-level chunking that keeps source segments isolated, preserves
  document/segment/page metadata and assigns sequential document-wide indexes.
- Low-level splitters preserve all text; document-level chunking omits
  whitespace-only windows and rejects documents with no meaningful output.
- Character sizes are not embedding-model token limits; no tokenizer, semantic
  chunking or ingestion-pipeline integration has been added.
- On 2026-12-11, pytest collected 110 tests: 110 passed in 1.75 seconds.
- Ruff import ordering, full linting and formatting passed. Required ValueError
  behavior for invalid value types is retained with narrow lint suppressions.

### Phase 2.6A: Structured content fingerprints

Status: Standalone component implemented; integration pending.

- SHA-256 schema version 1 fingerprints normalized structured extracted content,
  including content type and segment boundaries, indices and page numbers.
- Candidate matching preserves distinct document identities and requires trusted
  caller scoping; it implements no authorization, global index, merge or deletion.
- Fingerprints are not raw file hashes or semantic similarity measurements.
- On 2026-12-11, 131 tests passed in 1.23 seconds; Ruff import ordering,
  linting and formatting checks and `git diff --check` passed.

### Phase 2.6B: Document read authorization

Status: Standalone immutable models and read decision implemented; enforcement
and authentication integration pending.

- User context and document policies validate case-sensitive identifiers and
  immutable grant sets. Ownership, individual and role grants are supported.
- Decisions deny missing or invalid inputs, mismatched documents and different
  tenants before considering grants; no implicit admin access exists.
- Authentication and trusted policy storage must supply the data. Future
  retrieval must enforce permissions and recheck before LLM context construction.
- Matching fingerprints confer no permissions. Until enforcement is integrated,
  use only synthetic or public test data for raw ingestion.
- On 2026-12-11, 232 tests passed in 1.42 seconds. Ruff import ordering,
  linting and formatting checks and `git diff --check` passed; a narrow lint
  suppression preserves the requested ValueError for invalid grant types.

### Phase 2.7: In-memory ingestion pipeline

Status: Synchronous orchestration implemented; persistence and enforcement pending.

- Validates a trusted user context, then loads, normalizes, fingerprints,
  assigns owner-only permissions and chunks each document.
- Returns an in-memory snapshot; callers must keep mutable content consistent
  with its fingerprint. Stage errors propagate without a successful result.
- Trusted callers must authorize uploads and supply trusted local paths. A valid
  context does not authenticate a user and this is not a public upload endpoint.
- Fingerprints do not grant access; no duplicate search or automatic merging is
  performed. Permission-scoped persistent matching remains future work.
- Chunk limits count characters, and large inputs or overlap can consume
  substantial memory. Persistence, embeddings and retrieval enforcement are absent.
- Use only synthetic or public documents until full enforcement is integrated.
- On 2026-12-11, 257 tests passed in 1.94 seconds. Ruff import ordering,
  linting and formatting checks and `git diff --check` passed.

### Phase 2.8: Chunk output resource hardening

Status: Implemented for document-level chunk output.

- Fixed and recursive chunking use internal lazy window generation; public
  splitters retain their list-returning APIs for bounded, trusted inputs.
- Document-wide budgets cap generated windows at 10,000 and their total length
  at 20,000,000 characters, including whitespace-only windows and overlap.
  Limits are checked before retaining each Chunk, avoiding post-allocation checks.
- These are not comprehensive CPU, parser or memory limits. Character counts are
  not tokenizer-aware; file access and PDF parsing are not isolated from
  untrusted inputs. No public upload security, verified authentication,
  persistent policy storage or retrieval authorization exists yet. Continue to
  use only synthetic or public documents.
- On 2026-12-11, 299 tests passed in 1.76 seconds. Ruff import ordering, linting
  and formatting checks and `git diff --check` passed.
