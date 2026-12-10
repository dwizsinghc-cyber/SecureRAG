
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

Defines Document and Chunk entities using Python
dataclasses and UUID-based identifiers.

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

Contains automated unit tests for core components.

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
