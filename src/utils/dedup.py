"""Deduplication utilities — ID-based, string similarity, and semantic embeddings."""
from __future__ import annotations

from difflib import SequenceMatcher
from typing import TYPE_CHECKING

from src.models.schemas import VideoCandidate

if TYPE_CHECKING:
    from src.memory.embeddings import EmbeddingManager

TITLE_SIMILARITY_THRESHOLD = 0.80
SEMANTIC_SIMILARITY_THRESHOLD = 0.85


def is_near_duplicate(title_a: str, title_b: str) -> bool:
    """Check if two titles are near-duplicates using SequenceMatcher."""
    return SequenceMatcher(None, title_a.lower(), title_b.lower()).ratio() >= TITLE_SIMILARITY_THRESHOLD


def deduplicate(
    new_candidates: list[VideoCandidate],
    existing: list[VideoCandidate],
    seen_ids: set[str],
    embedding_manager: EmbeddingManager | None = None,
) -> list[VideoCandidate]:
    """Remove exact ID duplicates and near-duplicate titles.

    When an embedding_manager is provided, uses cosine similarity (0.85 threshold)
    for semantic dedup. Falls back to SequenceMatcher otherwise.

    Returns only the genuinely new candidates.
    """
    existing_titles = [c.title for c in existing]
    unique = []

    # Pre-compute embeddings for existing titles if semantic dedup is available
    existing_embeddings = None
    if embedding_manager and existing_titles:
        existing_embeddings = embedding_manager.embed_batch(existing_titles)

    for candidate in new_candidates:
        # Step 1: Exact ID match
        if candidate.video_id in seen_ids:
            continue

        # Step 2: Title similarity check
        all_titles = existing_titles + [c.title for c in unique]

        if embedding_manager:
            # Semantic dedup via embeddings
            candidate_emb = embedding_manager.embed(candidate.title)

            # Check against existing + already-accepted
            if existing_embeddings is not None and len(existing_embeddings) > 0:
                sims = embedding_manager.cosine_similarity_matrix(
                    candidate_emb, existing_embeddings
                )
                if sims.max() >= SEMANTIC_SIMILARITY_THRESHOLD:
                    continue

            # Check against already-accepted in this batch
            if unique:
                accepted_embs = embedding_manager.embed_batch([c.title for c in unique])
                sims = embedding_manager.cosine_similarity_matrix(
                    candidate_emb, accepted_embs
                )
                if sims.max() >= SEMANTIC_SIMILARITY_THRESHOLD:
                    continue
        else:
            # Fallback: SequenceMatcher
            if any(is_near_duplicate(candidate.title, t) for t in all_titles):
                continue

        unique.append(candidate)

    return unique