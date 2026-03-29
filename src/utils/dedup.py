"""Deduplication utilities — ID-based and semantic (title similarity)."""
from __future__ import annotations

from difflib import SequenceMatcher

from src.models.schemas import VideoCandidate

TITLE_SIMILARITY_THRESHOLD = 0.80


def is_near_duplicate(title_a: str, title_b: str) -> bool:
    """Check if two titles are near-duplicates using SequenceMatcher."""
    return SequenceMatcher(None, title_a.lower(), title_b.lower()).ratio() >= TITLE_SIMILARITY_THRESHOLD


def deduplicate(
    new_candidates: list[VideoCandidate],
    existing: list[VideoCandidate],
    seen_ids: set[str],
) -> list[VideoCandidate]:
    """Remove exact ID duplicates and near-duplicate titles.

    Returns only the genuinely new candidates.
    """
    existing_titles = [c.title for c in existing]
    unique = []

    for candidate in new_candidates:
        # Exact ID match
        if candidate.video_id in seen_ids:
            continue

        # Near-duplicate title match against existing AND already-accepted new
        all_titles = existing_titles + [c.title for c in unique]
        if any(is_near_duplicate(candidate.title, t) for t in all_titles):
            continue

        unique.append(candidate)

    return unique
