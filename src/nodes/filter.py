"""Filter node — dedup, constraint filtering, and diversity enforcement."""
from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

from src.models.schemas import VideoCandidate
from src.utils.dedup import deduplicate

if TYPE_CHECKING:
    from src.memory.embeddings import EmbeddingManager

MAX_VIDEOS_PER_CHANNEL = 2


def filter_candidates(
    new_candidates: list[VideoCandidate],
    existing_candidates: list[VideoCandidate],
    seen_ids: set[str],
    preferences: dict | None = None,
    embedding_manager: EmbeddingManager | None = None,
) -> list[VideoCandidate]:
    """Apply dedup, constraint filtering, and diversity caps.

    Returns the filtered list of genuinely new, diverse candidates.
    """
    prefs = preferences or {}

    # Step 1: Dedup (ID + title similarity, or semantic if embeddings available)
    unique = deduplicate(new_candidates, existing_candidates, seen_ids, embedding_manager)

    # Step 2: Constraint filtering
    filtered = []
    avoid_terms = [t.lower() for t in prefs.get("avoid", [])]
    min_duration = prefs.get("min_duration_seconds", 0)
    max_duration = prefs.get("max_duration_seconds", 0)

    for candidate in unique:
        title_lower = candidate.title.lower()
        desc_lower = candidate.description.lower()

        # Skip if title/description contains avoid terms
        if any(term in title_lower or term in desc_lower for term in avoid_terms):
            continue

        # Duration filters
        if min_duration and candidate.duration_seconds < min_duration:
            continue
        if max_duration and candidate.duration_seconds > max_duration:
            continue

        filtered.append(candidate)

    # Step 3: Channel diversity cap
    # Count how many videos per channel already exist
    existing_channel_counts = Counter(c.channel_id for c in existing_candidates)
    diverse = []

    for candidate in filtered:
        current_count = existing_channel_counts.get(candidate.channel_id, 0)
        new_count = sum(1 for c in diverse if c.channel_id == candidate.channel_id)
        if current_count + new_count < MAX_VIDEOS_PER_CHANNEL:
            diverse.append(candidate)

    return diverse
