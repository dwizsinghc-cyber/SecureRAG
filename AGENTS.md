# SecureRAG — Development Instructions

## Project Objective

Build a permission-aware hybrid RAG system with an automated evaluation harness. This is a high-quality student portfolio project targeting SDE and AI engineering internships and placements in 2027–2028.

## Development Rules

- Implement only the explicitly requested component.
- Never implement future roadmap components without approval.
- Preserve the existing modular monolith architecture.
- Prefer simple, readable, maintainable code.
- Avoid unnecessary abstractions, dependencies and design patterns.
- Inspect existing code before making changes.
- Preserve existing functionality and backward compatibility where reasonable.
- Do not rewrite unrelated files.
- Use type annotations and meaningful names.
- Explain non-obvious engineering decisions.
- Prioritize correctness, security and reliability.
- Prioritize working end-to-end functionality over defensive boilerplate.
- Do not invent metrics, benchmarks or test results.

## Testing

- Write automated tests for every significant component.
- Include relevant edge cases and regression tests.
- Prioritize meaningful security, correctness and integration tests; avoid
  exhaustive testing of minor helpers.
- Retain existing tests and add only meaningful tests.
- Run the complete pytest suite after implementation.
- Run Ruff linting and formatting checks.
- Do not weaken tests merely to make them pass.
- Report actual test results and unresolved failures.

## Security

- Never commit credentials, secrets or private documents.
- Never log confidential document contents.
- Use synthetic or public test data.
- Treat authorization as an application-level responsibility.
- Preserve permission-aware retrieval requirements.
- Do not expose unauthorized document content.
- Verify external API data-handling policies before processing sensitive documents.

## Documentation

- Keep docs/ARCHITECTURE.md and docs/PROGRESS.md synchronized with implemented functionality.
- Clearly distinguish implemented functionality from planned functionality.
- Record actual test results.
- Document limitations and important architecture decisions.

## Learning Requirements

The developer is a second-year B.Tech student learning AI engineering.

- Explain important new functions and their responsibilities.
- Summarize implementation decisions and alternatives.
- Explain important algorithms and data structures.
- Identify interview-relevant concepts.
- Keep routine boilerplate explanations concise.
- ChatGPT teaches core concepts before implementation.
- The project owner personally implements or attempts cosine similarity,
  permission-filtered SQL retrieval, RRF and core evaluation metrics.
- Codex assists with integration, infrastructure, boilerplate, tests and docs.

## V1 Scope and Roadmap

- Phase 1: Engineering foundations — completed.
- Phase 2: Document ingestion, chunking, fingerprinting, permissions and
  resource hardening — completed; application-wide enforcement remains planned.
- Phase 3: Hosted embeddings, PostgreSQL, pgvector, transactions and
  permission-aware vector retrieval.
- Phase 4: Hosted LLM generation, citations, abstention, FastAPI, JWT and early
  deployment of a working vector-based RAG backend.
- Phase 5: PostgreSQL full-text search (`tsvector`, GIN, `ts_rank`), RRF hybrid
  retrieval and lightweight evaluation.
- Phase 6: Final integration testing, deployment improvements, documentation,
  optional minimal frontend and interview preparation.

Use hosted embedding and LLM APIs with simple, replaceable provider integration.
Use PostgreSQL and pgvector for storage and semantic retrieval; PostgreSQL full-text
search is not BM25. Preserve tenant isolation and permission models, enforce
authorization before retrieval results reach the LLM, and recheck before context
assembly. Plan simple JWT access tokens and established secure password-hashing
libraries. Prefer Neon for managed PostgreSQL and Render for hosting, subject to
verification of current limits. Swagger UI is sufficient for the initial demo.
Use a small manually labelled evaluation dataset for Recall@K, MRR, latency and
permission-leakage checks. Target approximately 40–60 remaining engineering and
learning hours within a four-week scope cap; this is an estimate, not a guarantee.

V1 excludes cross-encoder reranking, custom HNSW, custom BM25, Redis, job queues,
asynchronous ingestion, microservices, Kubernetes, advanced evaluation platforms,
model training and elaborate frontend development.

## Git Rules

- Never commit or push without explicit user approval.
- Never perform destructive Git operations.
- Do not overwrite unrelated user changes.
- Summarize modified files before requesting approval.

## Completion Report

After every implementation task, report:

1. Files created or modified.
2. Implementation summary.
3. Important functions to study.
4. Engineering decisions and trade-offs.
5. Actual test and lint results.
6. Known limitations.
7. Suggested Git commit message.
