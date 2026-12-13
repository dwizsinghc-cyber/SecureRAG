"""Synchronous permission-aware question answering."""

import json
import re

from app.core.config import Settings, load_settings
from app.core.exceptions import InvalidGenerationError
from app.core.permissions import UserContext
from app.generation.context import build_context, recheck_sources
from app.generation.models import ABSTENTION, Answer
from app.retrieval.hybrid_search import search_hybrid


def validate_response(raw: str, sources: dict) -> Answer:
    if not isinstance(raw, str):
        raise InvalidGenerationError("Invalid response structure")
    if len(raw) > 20000:
        raise InvalidGenerationError("Response exceeds size limit")
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        raise InvalidGenerationError("Invalid JSON") from None
    try:
        answer, ids, abstained = (
            value["answer"],
            value["citation_ids"],
            value["abstained"],
        )
        if (
            not isinstance(answer, str)
            or not answer.strip()
            or not isinstance(ids, list)
            or any(not isinstance(i, str) for i in ids)
            or type(abstained) is not bool
        ):
            raise ValueError
    except (ValueError, TypeError, KeyError):
        raise InvalidGenerationError("Invalid response structure") from None
    if len(ids) != len(set(ids)):
        raise InvalidGenerationError("Duplicate citation IDs")

    # Catch malformed citation-like brackets, including grouped or incomplete IDs.
    candidates = re.findall(r"\[\s*(?:[sS]|\d)[^\]]*(?:\]|$)|(?<!\[)\bS\d+\]", answer)
    if any(not re.fullmatch(r"\[S[1-9][0-9]*\]", item) for item in candidates):
        raise InvalidGenerationError("Malformed inline citation")
    markers = {item[1:-1] for item in candidates}
    if abstained:
        if ids or markers:
            raise InvalidGenerationError("Invalid abstention response")
        return Answer(ABSTENTION, [], True)
    if not ids:
        raise InvalidGenerationError("Missing citation IDs")
    if not set(ids) <= sources.keys():
        raise InvalidGenerationError("Unknown citation ID")
    if markers and markers != set(ids):
        raise InvalidGenerationError("Inconsistent inline citations")
    if not markers:
        answer = answer.rstrip() + " " + " ".join(f"[{item}]" for item in ids)
    return Answer(answer, [sources[i] for i in ids], False)


def answer_question(
    connection,
    user: UserContext,
    question: str,
    embedder,
    generator,
    settings: Settings | None = None,
) -> Answer:
    settings = settings or load_settings()
    if not isinstance(user, UserContext):
        raise TypeError("A trusted user context is required")
    if (
        not isinstance(question, str)
        or not question.strip()
        or len(question) > settings.max_question_chars
    ):
        raise ValueError("Question is empty or exceeds the character limit")
    hits = search_hybrid(
        connection,
        user,
        question,
        embedder.embed_query(question),
        settings.retrieval_top_k,
    )
    current = recheck_sources(connection, user, hits)
    context, sources = build_context(current, settings.max_context_chars)
    if not sources:
        return Answer(ABSTENTION, [], True)
    return validate_response(generator.generate(question, context), sources)
