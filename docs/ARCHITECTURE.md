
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
segments, the existing document text is normalized. This is not yet
connected to an ingestion pipeline.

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
- Text-based document loading is implemented.
- Chunking and integrated ingestion are pending.
- OCR and advanced PDF layout extraction are unsupported.
- Untrusted public file uploads are not supported yet.
- Permission metadata and authorization are pending.
- Cross-object metadata consistency checks are pending.
- Database integration is pending.
