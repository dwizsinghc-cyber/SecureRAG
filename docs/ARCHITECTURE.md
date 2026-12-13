
# SecureRAG — Architecture

## Project Objective

Build a permission-aware hybrid Retrieval-Augmented
Generation system with an automated evaluation harness.

## Architecture Style

Modular monolith.

The application is organized into independent modules
within a single backend application.

This approach reduces deployment complexity while
maintaining separation of responsibilities.

## Current Components

### Container execution

The Dockerfile builds an application image from the official Python 3.14 slim
base and project runtime dependencies. It runs Uvicorn as a non-root user with
one worker and proxy headers disabled. Temporary storage supports request spooling
and uploads. An image is a packaged filesystem and configuration; a container is
an instance of it.

The Compose app profile is opt-in. The app waits for the PostgreSQL health check,
connects to `postgres:5432` on the Compose network and publishes port 8000 only
on host loopback. Host PostgreSQL access remains `127.0.0.1:5433`. Database
storage uses the existing named volume. Runtime environment variables supply
secrets, which are excluded from the build context. Production startup requires
JWT, Gemini and explicit database settings.
Schema initialization is an explicit, non-destructive command and requires the
vector extension. The app health check measures liveness, not dependency readiness.
One worker keeps the in-memory rate limiter in a single process; counters still
reset on restart and are not shared across containers.

### Production startup and readiness

`app/main.py` configures documentation routes when the app is created and
validates production settings during FastAPI lifespan startup. A change of
production mode between construction and startup fails closed. Production
requires a valid JWT configuration, Gemini key and explicit PostgreSQL settings.
Startup checks the existing resource-limit constants without contacting Gemini.
Swagger UI, ReDoc and OpenAPI are disabled in production. Development retains
documentation and can start without external credentials.

`GET /health` is a liveness check. `GET /ready` validates essential settings
and runs `SELECT 1` using a five-second overall deadline; failures return a
generic HTTP 503 response. On Windows, the database probe uses a selector event
loop in a worker thread because Psycopg does not support the default Proactor
loop. Readiness does not check Gemini availability, API-key validity or complete
schema correctness. HTTPS, deployment configuration and broader operational
controls remain necessary.

### Access tokens

Phase 4.3 is complete for the current authentication scope. The reported live
checks confirmed bearer challenges, an authorized cited answer and two subsequent
abstentions in the planned isolation sequence. Manual malformed-token rejection
remains pending; automated token verification tests passed. Connection-level
resource controls, secure environment configuration and HTTPS
remain deployment prerequisites.

`app/auth/tokens.py` creates HS256-signed tokens containing `sub`,
`tenant_id`, `iat`, `exp`, `iss` and `aud`. The default lifetime is
30 minutes. Verification fixes the accepted algorithm to HS256 and checks
signature, required claims, timestamps, issuer, audience and identity values.
The returned claims do not establish that an account exists or is active.
Token configuration is validated when these functions are used. The secret
requires at least 32 UTF-8 bytes; its entropy depends on how it is generated.

JWT payloads are encoded and readable by token holders. The login endpoint checks
the tenant-scoped account, verifies the password and active status, and signs a
token from the stored identity. Missing accounts receive a dummy password check.
Login failures share a generic response, and timing differences are still
possible. The document and question endpoints
require a bearer token. Each request verifies the token and loads the matching
active account by user and tenant ID. The resulting trusted context has no roles.

`scripts/create_user.py` creates accounts from an interactive private password
prompt with confirmation. It uses the same password utilities and repository as
login and does not expose public registration.

### User storage and password hashing

`app/auth/passwords.py` uses pwdlib's recommended Argon2id configuration.
The library generates salts and stores them with the hash. Passwords must be
nonempty UTF-8 and at most 1,024 bytes; invalid verification inputs and
malformed hashes return false. Passwords are not truncated.

The `users` table stores text user IDs, tenant IDs, usernames, password hashes,
active status and creation time. User IDs are unique and usernames are unique
within each tenant. `app/db/user_repository.py` accepts an already encoded
Argon2id hash, inserts in a transaction and provides tenant-scoped lookups.
The internal user model omits its hash from its representation.

Schema initialization creates the table when missing and does not migrate
existing table definitions. There is no foreign key from existing documents
to users. Documents owned by the former `local-user` development identity are
not automatically associated with a stored account or accessible to new accounts.

### Local API

Phase 4.2 is complete for the local API scope. The project owner verified
health, documentation, synthetic document upload, cited answers, abstention and
empty-question validation through HTTP. Connection-level resource controls remain
outstanding.

### In-memory rate limits

`app/api/rate_limit.py` uses per-policy deques of monotonic timestamps under a
lock. Each request removes expired entries and timestamps before checking its
sliding 60-second window. Login is limited to five requests per ASGI client IP;
after authentication, document uploads allow five requests and questions allow
15 requests per tenant/user. Login middleware runs after body-size enforcement
and before login parsing and account lookup. Protected limits run after account
authentication and before endpoint work. Health has no rate limit.

The limiter stores hashes of identity tuples and at most 10,000 active
identity-policy entries. It denies new entries when full, without evicting active
entries, until the earliest entry expires. A denial returns 429 and `Retry-After`.
State is process-local, resets on restart and is not coordinated across workers.
The application does not parse forwarded headers. The ASGI server must only trust
proxy headers from explicitly trusted proxies. Local Uvicorn runs with proxy
headers disabled. Slow or distributed traffic and aggregate resource exhaustion
remain possible.

`app/main.py` creates the FastAPI application and exposes `GET /health`.
`app/api/schemas.py` defines its Pydantic response. FastAPI generates OpenAPI
and Swagger UI documentation. The liveness response requires no external
services or credentials and does not report PostgreSQL or Gemini readiness.
The application is currently intended for localhost development.

`POST /documents` uses FastAPI's multipart upload and an authenticated identity.
The endpoint validates the original filename, copies data incrementally to a
server-controlled temporary directory, applies the loader's 10 MiB limit, and
reuses ingestion, Gemini embeddings and transactional PostgreSQL persistence.
The upload-reported MIME type is not used to select a loader. The file, temporary
directory, embedding client and database connection are closed after use.
The client receives only the ID, original filename and chunk count.

This interface is intended only for localhost and synthetic or public documents.
An endpoint file-size check happens after multipart parsing and cannot bound the
complete incoming HTTP body, including multipart fields and overhead.

`app/api/request_size.py` is pure ASGI middleware that checks Content-Length and
counts bytes as they arrive before FastAPI parses a request. Login, questions and
all other HTTP paths have a 16 KiB body limit. The document path has an 11 MiB
body limit, covering the existing 10 MiB file limit and 1 MiB multipart overhead.
Bodies beyond the limit receive 413. Invalid or duplicate Content-Length headers
receive 400. A declared length must match received bytes. A disconnect before
completion stops processing.

The middleware buffers incrementally using a spooled temporary file, holding at
most 64 KiB there in memory before switching to disk, then replays accepted
requests to the application. This prevents over-limit streamed requests from
reaching dependencies and endpoint logic, at the cost of buffering latency and
temporary disk use. The ASGI server may itself buffer network data. Concurrent
requests, slow connections and distributed traffic still require resource
controls outside these per-request limits.

`POST /questions` validates a JSON question against the configured character
limit and invokes the existing synchronous question-answering pipeline with the
authenticated identity. The pipeline performs permission-aware retrieval,
rechecks current access and resolves citations from trusted source metadata.
Clients receive the answer, citation metadata and abstention flag. Valid
abstentions return HTTP 200; provider, authorization-check and database failures
produce error responses. Request validation responses do not echo the question.
The provider clients and database connection are closed on success and failure.

### Document Loaders

File: app/ingestion/loaders.py

Supports UTF-8 plain text, Markdown and text-based
PDF documents.

Uses Python pathlib for file handling and PyMuPDF
for PDF text extraction.
Normalizes platform-specific line endings to LF.
Provides a common load_document() entry point.

Validates regular files, supported extensions, non-empty input,
UTF-8 text, PDF headers and extractable content. Limits are
10 MiB per file, 500 PDF pages and 5,000,000 extracted characters.
Text files containing null characters are rejected.

Text and Markdown produce one segment. PDFs produce one segment
per non-empty extracted page, preserving original one-based page
numbers. All segments reference their parent document.

Scanned PDFs requiring OCR and password-protected
PDFs are not currently supported.

### Text Preprocessing

File: app/ingestion/preprocessing.py

Standalone preprocessing normalizes Unicode to NFC and CRLF or CR
line endings to LF without collapsing or trimming whitespace. It copies
documents and segments, preserves identity and source metadata, and
rejects mismatched parent IDs and documents without meaningful text.
When segments exist they are authoritative: their normalized text is
joined in list order with two newlines, matching the PDF loader. Without
segments, the existing document text is normalized. The ingestion pipeline uses
this component after loading.

### Character-based Chunking

File: app/ingestion/chunking.py

Provides dependency-free fixed-size/sliding-window and recursive character
chunking. Fixed chunking uses an exact stride of `chunk_size - overlap`.
Recursive chunking prioritizes paragraph breaks, line breaks, spaces and then
character slicing; it greedily merges fitting pieces. Its requested overlap is
a target: it is reduced when the next recursive piece would otherwise exceed
the character limit.

All low-level splitters preserve input text and whitespace exactly. With zero
overlap their chunk output can be joined to reconstruct the input. At the
document level, whitespace-only source units and windows are omitted because
they are not useful retrieval units. Existing document segments are
authoritative, are processed independently, and preserve document, segment and
page metadata. Document-wide chunk indices are sequential; chunks never cross
segment boundaries.

Character count is an inexpensive, deterministic size measure. It does not
guarantee an embedding model's token limit, because tokenizers can map the same
number of characters to different token counts. Token-aware and semantic
chunking are not implemented.

For a document of n characters, fixed chunking runs in O(n) time. Recursive
splitting and merging are O(n) for the bounded separator passes, excluding the
size of the returned chunks; overlap naturally increases returned data volume.

Internally, both strategies yield windows lazily. Public `split_fixed` and
`split_recursive` still return lists and are intended for bounded, trusted input.
`chunk_document` counts every generated window, including whitespace-only windows,
across all segments before creating its Chunk: at most 10,000 windows and
20,000,000 total window characters, including repeated overlap. Exactly those
limits are allowed. Exceeding either raises an ingestion error, with no partial
result. Incremental checks prevent allocating an entire amplified output before
detecting a limit; they are not comprehensive CPU, parser or memory guarantees.

### Structured content fingerprints

File: app/ingestion/fingerprints.py

Schema version 1 hashes canonical JSON containing content type and either
normalized document text or ordered segment texts, indices and page numbers.
Document identity and filenames are excluded: distinct document IDs can have
the same content fingerprint without being merged. This represents normalized
structured extracted content, not raw file bytes or semantic similarity.

Computing a fingerprint takes O(n) time and space in the serialized content
size. Candidate matching scans linearly and hashes each candidate, taking time
proportional to their total content size. No persistent index is maintained.
The trusted caller must scope candidates: global duplicate searches can reveal
the existence of inaccessible documents. This utility does not authorize access.
A future persistent index could be permission-scoped, with authorization enforced
by the application. The pipeline computes fingerprints but does not run matching.

### In-memory ingestion pipeline

File: app/ingestion/pipeline.py

The synchronous pipeline validates a trusted user context before file access,
then loads, preprocesses, fingerprints, creates owner-only permissions, and
chunks the document using the existing components. Errors propagate to the
caller without a successful partial result. `IngestionResult` holds the document,
fingerprint, permissions and chunks as an in-memory snapshot. Document and Chunk
objects are mutable: callers must not modify content while relying on its hash.

The caller must construct the UserContext from trusted identity information and
authorize document creation and upload. A valid context is not proof of
authentication. Paths must come from a trusted local workflow, not arbitrary
untrusted API parameters; the pipeline must not be exposed as a public upload
endpoint. Permission metadata does not enforce retrieval or generation access,
and fingerprints never grant authorization. Do not ingest confidential documents
until complete permission enforcement is integrated.

There is no automatic duplicate search, rejection, merge or deletion. Persistent
permission-scoped duplicate detection remains future work. Chunk limits measure
characters, not model tokens. Processing and results are in memory; large inputs
or high overlap can consume substantial memory and CPU despite loader limits.
The manual workflow in `scripts/check_vector_retrieval.py` passes this result
to embedding and persistence before running a permission-aware search.

### Local PostgreSQL and pgvector setup

Root-level `compose.yaml` configures `pgvector/pgvector:pg17` with database and
user `securerag`, a password supplied via `POSTGRES_PASSWORD`, loopback-only host
port `127.0.0.1:5433`, a persistent named volume and a readiness healthcheck.
The password belongs in the ignored `.env` or the environment, not version
control. PostgreSQL only applies initial user and password settings when a fresh
data volume is initialized; changing the variable later does not change an
existing database password.

The local container was verified healthy with PostgreSQL 17.12 and pgvector
1.0.0 enabled. A temporary-table cosine similarity demonstration returned 1, 0
and -1 for parallel, orthogonal and opposite unit vectors, respectively.
Port 5433 avoids the existing PostgreSQL listener on host port 5432. The
application provides explicit schema initialization, transactional persistence
and permission-aware retrieval.

### PostgreSQL persistence

`app/db/connection.py` opens Psycopg connections using environment settings;
it does not load `.env`. `python -m app.db.connection` initializes missing tables
and indexes, assuming the vector extension is already enabled. This non-destructive
initializer is repeatable but does not migrate or validate existing table shapes.

`app/db/schema.sql` stores document text, content hash, tenant and owner; ordered
source segments; user/role grants; and document chunks with source metadata and
`vector(768)` embeddings. IDs use text to match the domain models. Primary keys,
foreign keys and uniqueness constraints reject duplicate IDs and broken links.
`app/db/repository.py` validates snapshot relationships and vectors, then persists
the document, segments, grants and chunks in one transaction on an idle connection.
Embedding calls happen before persistence and outside the transaction. This layer
does not authenticate users or enforce retrieval authorization.

### Permission-aware keyword search

`app/retrieval/keyword_search.py` searches chunk text with PostgreSQL's English
full-text configuration. `plainto_tsquery` turns the input into lexemes,
`to_tsvector` and `@@` select matching chunks, and `ts_rank` orders them by
relevance. A GIN expression index uses the same text-search configuration.
The result carries a keyword rank alongside chunk and document metadata.

Keyword and vector queries share the tenant, owner, user-grant and role-grant
SQL predicate. Authorization is applied before the result limit. Ties use chunk
ID order. Blank input returns no results, as do queries containing only English
stop words. English stemming and plain query parsing limit matching behavior.
PostgreSQL `ts_rank` is not BM25.

### Hybrid retrieval

`app/retrieval/hybrid_search.py` combines the independently permission-filtered
vector and keyword rankings using reciprocal rank fusion. Each result contributes
`1 / (60 + rank)`, with ranks starting at one; a dictionary accumulates scores by
chunk ID. Results are deduplicated and ordered by descending RRF score, then
chunk ID. Each search returns up to twice the requested final count, capped at
its existing limit of 100. The RRF score is neither cosine similarity nor
`ts_rank`. Standalone searches remain available for evaluation.

The two searches run sequentially and use the same trusted identity and SQL read
policy. The generation pipeline rechecks permissions and refreshes source text
before assembling context. Hybrid retrieval still depends on the embedding service;
it does not fall back silently when either search fails.

### Retrieval evaluation

`scripts/evaluate_retrieval.py` compares vector, keyword and hybrid retrieval
over 13 manually labelled synthetic questions and 11 one-chunk documents. It
uses Gemini document and question embeddings, reusing each question vector for
vector and hybrid search. The fixtures include semantic, keyword, mixed and
permission-isolation cases. Database fixtures live in a transaction-scoped schema
that is rolled back, leaving existing data untouched.

For each method, document IDs are deduplicated in order within the original five
returned chunks. Recall@5 is the fraction of labelled relevant documents found;
MRR@5 averages the reciprocal rank of the first relevant document. Questions
without any authorized relevant document are excluded from those averages but
included in the unauthorized-chunk count. Leakage is measured against explicit
fixture allowlists, independently of the retrieval SQL. These small synthetic
results are illustrative, not a representative benchmark or security guarantee.

The reported live-embedding run on 13 questions and 11 synthetic documents had
Recall@5 and MRR@5 of 1.000/1.000 for vector, 0.500/0.500 for keyword, and
1.000/1.000 for hybrid, with zero unauthorized chunks for each. Vector and
hybrid tied; no latency result was reported.

### Permission-aware exact vector search

`app/retrieval/vector_search.py` accepts a Psycopg connection, trusted
`UserContext`, 768-dimensional query and integer `top_k` from 1 to 100.
The document join supplies the tenant and owner for each chunk. The parameterized
query requires a tenant match plus ownership, an explicit user grant or any
matching role grant. An empty role list leaves ownership and user grants in
effect. SQL applies this policy before selecting the nearest chunks.

The query orders by pgvector cosine distance, then chunk ID for ties. Each
result carries the chunk ID, document ID, filename, text, page number and
similarity (`1 - distance`). Scoring is exact over eligible chunks, so work grows
with the eligible corpus. A shared parameter encoder rejects invalid dimensions,
nonfinite values and zero vectors. It bounds vector norms to the inclusive range
2⁻⁶³ to 2⁶³ so pgvector can accumulate squared norms in single precision.
Unit-normalized Gemini embeddings fall within this range. Direct SQL writes
bypass the repository check.

### Grounded generation

`app/generation/pipeline.py` embeds the question, retrieves permitted chunks using
hybrid search
and rechecks tenant, owner, user and role access with a parameterized database
query. The recheck fetches current text and metadata in retrieval order.
It then serializes evidence as bounded JSON with temporary source IDs. The
application maps those IDs to chunk, document, filename and page metadata.
Sources that exceed the remaining budget are skipped.

Gemini receives separate system instructions and JSON source data and returns
structured JSON. The application validates the fields, response size, inline
markers and citation ID set, and resolves citations from its own mapping. Empty
context and model abstention return a standard abstention. Invalid output and
provider or authorization-check failures raise distinct controlled errors.
If valid structured IDs have no inline markers, markers are appended in ID order.
This provides answer-level attribution rather than precise claim-level attribution.
Citation validation does not verify factual support or prevent prompt injection.
The configurable default is `gemini-3.1-flash-lite`, with Google-documented
structured output and free-tier text generation subject to project quotas.
Google lists May 7, 2027 as its shutdown date.

Access checks are application-enforced and can race with a subsequent
permission or content change. Callers must provide trusted identity and use
normal read-committed database snapshots. Gemini receives the question and
authorized evidence, and free-tier data may be used to improve products.
Use synthetic or public data until the full security workflow is ready.

### Gemini embedding service

File: app/embeddings/service.py

Uses the Gemini Developer API `gemini-embedding-001` with 768 dimensions and
L2 normalization. Documents use `RETRIEVAL_DOCUMENT`, queries use
`RETRIEVAL_QUERY`; synchronous document requests are batched (32 by default).
The service owns and closes its real client; injected clients remain caller-owned.
Failures are sanitized, bounded to one request attempt, and no partial result is
returned. Token counts are checked per input before embedding; the conservative
2,040-token ceiling reserves eight of the documented 2,048 tokens for model
overhead. Character-based chunk sizes alone cannot guarantee this limit. Token
counting adds requests and depends on provider behavior. The project owner
reported a successful live synthetic-data smoke test; it does not establish
behavior for every input or enforce authorization.

Use only synthetic or public data. Gemini's free tier is subject to availability
and quotas, and content may be used to improve products. Verify current pricing,
free-tier account status and data policies before use; never enable billing for
this zero-expenditure project. Manual smoke-test instructions are in README.md.

### Document read authorization

File: app/core/permissions.py

Frozen `UserContext` holds a trusted user ID, tenant ID and tenant-scoped roles;
frozen `DocumentPermissions` independently holds a document ID, tenant, owner,
individual user grants and role grants. Identifiers and immutable grant sets are
validated and case-sensitive. Authentication verifies identity; this standalone
authorization function only evaluates trusted identity and policy data.

The decision defaults to deny: it checks input types and the requested document
ID, matches the policy to that document, and enforces tenant isolation before
checking owner, individual user and role grants, in that order. No admin role or
public access is implicit. Matching fingerprints never grant authorization.

Identity, tenant membership and roles must eventually come from verified
server-side authentication and trusted storage; document policies must come from
trusted storage and be associated with the requested document. Exact vector
retrieval enforces this policy in SQL. Future LLM context construction must
recheck access. Raw ingestion remains restricted to synthetic or public data.

### Domain Models

File: app/core/models.py

Defines three internal data representations using
Python dataclasses:

- Document: complete extracted document content,
  identity, content type and source segments.
- DocumentSegment: source-level extracted text
  with segment index and optional page number.
- Chunk: searchable text with a document identifier,
  chunk index and optional source metadata.

Documents and chunks use UUID-based identifiers.

Segment and chunk indices are zero-based.
PDF page numbers are one-based.

Basic validation prevents negative indices and
non-positive page numbers.

### Configuration

File: app/core/config.py

Loads and validates application settings from
environment variables.

### Logging

File: app/core/logging_config.py

Provides centralized application logging with
configurable severity levels.

### Exceptions

File: app/core/exceptions.py

Defines application-specific exception types.

### Testing

Directory: tests/

Contains automated unit tests for core components
and domain model validation.

### Development Tooling

- pytest for automated testing.
- Ruff for linting and code formatting.
- Git and GitHub for version control.

## In-memory Document Ingestion Flow

Raw document
    -> File validation
    -> Document loader
    -> Extracted document segments
    -> Text normalization
    -> Structured fingerprint
    -> Owner-only permission metadata
    -> Chunking
    -> Structured chunks

Document loaders preserve source information.

Chunking operates on document segments
independently of the original file format.

Source metadata supports application-controlled citation mapping during answer
generation; citation validation does not prove factual support.

## V1 Status and Remaining Work

- Phase 3: Hosted embeddings, PostgreSQL, pgvector, transactions and exact
  permission-aware vector retrieval are implemented.
- Phase 4: Hosted generation, citations, abstention, FastAPI and JWT are
  implemented locally. Public deployment is outstanding; Swagger UI supports the
  local demo.
- Phase 5: PostgreSQL full-text search, RRF hybrid retrieval and a small synthetic
  retrieval evaluation are implemented. Latency has not been measured.
- Phase 6: Deployment improvements, further integration testing and interview
  preparation remain; a minimal frontend is optional.

Neon is the preferred managed PostgreSQL provider and Render the preferred web
host, subject to verification of current limits. These are plans, not deployed
components. V1 excludes cross-encoder reranking, custom HNSW, custom BM25, Redis,
job queues, asynchronous ingestion, microservices, Kubernetes, advanced evaluation
platforms, model training and elaborate frontend development.

## Engineering Principles

- Separation of concerns
- Explicit configuration
- Fail-fast validation
- Automated testing
- Secure defaults
- Maintainable implementation
- Measurable improvements

## Security Principles

- Never commit credentials or API keys.
- Never log confidential document contents.
- Enforce document permissions before retrieval
  results reach the generation model.
- Recheck authorization before context construction.
- Deny access when authorization cannot be verified.
- Avoid exposing inaccessible document existence.
- Use only synthetic or public data until access
  control is implemented and tested.
- Verify external API data-handling policies before processing sensitive documents.

## Current Limitations
- Text-based document loading and character-based chunking are implemented.
- The manual smoke scripts orchestrate ingestion through retrieval and generation. Running
  ingestion on its own still returns an in-memory snapshot.
- OCR and advanced PDF layout extraction are unsupported.
- Untrusted public file uploads are not supported yet.
- File access and PDF parsing are not isolated from untrusted inputs; use only
  synthetic or public documents. Character limits are not tokenizer-aware.
- Retrieval trusts the supplied identity and stored document grants.
  The API validates bearer tokens and active accounts; generation rechecks
  document authorization before assembling context.
- Cross-object metadata consistency checks are pending.
- Standalone ingestion returns an in-memory snapshot; the upload endpoint persists
  it. Database migrations are not implemented.
