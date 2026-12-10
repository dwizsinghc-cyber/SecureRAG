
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

## Planned Document Ingestion Flow

Raw document
    -> File validation
    -> Document loader
    -> Extracted document segments
    -> Text normalization
    -> Chunking
    -> Structured chunks

Document loaders will preserve source information.

Chunking will operate on document segments
independently of the original file format.

Source metadata will support verifiable citations
during answer generation.

## Planned Components

- Document ingestion
- Embedding generation
- Vector retrieval
- BM25 keyword retrieval
- Hybrid retrieval
- Reciprocal rank fusion
- Cross-encoder reranking
- Authentication and authorization
- Grounded answer generation
- Automated evaluation
- REST API
- Frontend
- Deployment infrastructure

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

## Current Limitations

- Document loading and chunking are not implemented yet.
- Permission metadata and authorization are pending.
- Cross-object metadata consistency checks are pending.
- Database integration is pending.
