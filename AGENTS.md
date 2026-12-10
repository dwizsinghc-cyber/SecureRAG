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
- Do not invent metrics, benchmarks or test results.

## Testing

- Write automated tests for every significant component.
- Include relevant edge cases and regression tests.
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
