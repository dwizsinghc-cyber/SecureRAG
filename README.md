
# SecureRAG

A Permission-Aware Hybrid Retrieval-Augmented Generation
System with an Automated Evaluation Harness.

## Overview

SecureRAG aims to provide secure and evidence-based
question answering over organizational documents.

The system will combine semantic search, lexical search,
hybrid retrieval, reranking, and document-level access
control to retrieve relevant and authorized information.

## Planned Features

- Document ingestion and text chunking
- Embedding-based semantic search
- BM25 lexical retrieval
- Hybrid retrieval using Reciprocal Rank Fusion
- Cross-encoder reranking
- Authentication and permission-aware retrieval
- Citation-backed answer generation
- Answer abstention when evidence is insufficient
- Automated retrieval and generation evaluation
- Security and regression testing

## Technology Stack

- Python
- FastAPI
- PostgreSQL and pgvector
- Sentence Transformers
- pytest
- Docker
- React and TypeScript

## Development Status

Currently in Phase 1: Engineering and AI Foundations.

The development environment has been configured.
Implementation of the retrieval and generation
pipelines has not yet started.



## Project Status

Phase 1 — Engineering Foundations: Complete

Phase 2 — Document Ingestion: Upcoming

## Running Tests

Install development dependencies:

    python -m pip install "pytest>=9,<10"

Run the test suite:

    python -m pytest -v

## Documentation

- [Development Progress](docs/PROGRESS.md)
- [Architecture](docs/ARCHITECTURE.md)