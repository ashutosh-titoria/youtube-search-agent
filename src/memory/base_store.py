"""Abstract interface for the agent's knowledge layer.

All knowledge store implementations must satisfy this contract.
This is the seam along which Cognee can swap in during Stage 3.
"""
from __future__ import annotations

from abc import ABC, abstractmethod


class BaseKnowledgeStore(ABC):
    """Abstract knowledge store interface.

    Implementations:
    - SQLiteKnowledgeStore (Stage 2) — local SQLite + embeddings, zero cost
    - CogneeKnowledgeStore (Stage 3) — full Cognee knowledge graph
    """

    # ── Write operations ─────────────────────────────────────────────

    @abstractmethod
    def store_video(self, video, score, strategy: str, goal_type: str) -> None:
        """Persist a video with its evaluation score."""

    @abstractmethod
    def store_channel_reputation(
        self, channel_id: str, channel_name: str, topic: str, score: float
    ) -> None:
        """Update channel reputation for a topic (incremental average)."""

    @abstractmethod
    def store_strategy_result(
        self, goal_keywords: str, strategy: str, satisfaction: int
    ) -> None:
        """Record which strategy worked for which goal type."""

    @abstractmethod
    def store_preference(
        self, preference: str, context: str, reason: str = ""
    ) -> None:
        """Store a contextual user preference."""

    @abstractmethod
    def store_negative_signal(
        self, channel_id: str, topic: str, reason: str = ""
    ) -> None:
        """Store a negative signal (channel to avoid for a topic)."""

    @abstractmethod
    def store_session(
        self,
        session_id: str,
        goal: str,
        goal_type: str,
        strategy_used: str,
        iterations_used: int,
        final_satisfaction: int,
        total_candidates: int,
        videos_returned: int,
    ) -> None:
        """Record search session metadata for analytics."""

    # ── Read operations ──────────────────────────────────────────────

    @abstractmethod
    def get_known_channels(
        self, topic: str, min_score: float = 6.0, limit: int = 10
    ) -> list[dict]:
        """Return channels known to be good for a topic."""

    @abstractmethod
    def get_best_strategy(self, goal_type: str) -> str | None:
        """Return the highest-satisfaction strategy for a goal type."""

    @abstractmethod
    def get_user_preferences(self, context: str) -> list[str]:
        """Return stored preferences relevant to a context."""

    @abstractmethod
    def get_known_videos(
        self, topic: str, min_score: float = 6.0, limit: int = 20
    ) -> list[dict]:
        """Return previously seen high-scoring videos for a topic."""

    @abstractmethod
    def get_channels_to_avoid(self, topic: str) -> list[str]:
        """Return channels with negative signals for a topic."""

    # ── Semantic operations (default: no-op for non-embedding stores) ─

    def semantic_search_videos(self, query: str, limit: int = 10) -> list[dict]:
        return []

    def semantic_search_channels(self, query: str, limit: int = 10) -> list[dict]:
        return []

    def is_semantically_similar(
        self, title_a: str, title_b: str, threshold: float = 0.85
    ) -> bool:
        return False

    # ── Graph operations (default: no-op for non-graph stores) ───────

    def get_channels_for_topic(self, topic: str) -> list[str]:
        return []

    def get_related_topics(self, topic: str) -> list[str]:
        return []

    # ── Concrete: build planner context from all knowledge sources ───

    def build_planner_context(self, goal: str, max_chars: int = 2000) -> str:
        """Assemble knowledge context string for the planner prompt.

        Calls abstract/concrete read methods and formats into a structured
        string. Enforces character limit to control prompt length.
        """
        sections = []

        # Known channels
        channels = self.get_known_channels(goal)
        if channels:
            lines = [f"  - {c['channel_name']} (avg {c['avg_score']:.1f}/10, seen {c['times_seen']}x)"
                     for c in channels[:5]]
            sections.append("Known good channels:\n" + "\n".join(lines))

        # Best strategy
        best = self.get_best_strategy(goal)
        if best:
            sections.append(f"Recommended starting strategy: \"{best}\"")

        # Known high-scoring videos
        videos = self.get_known_videos(goal)
        if videos:
            lines = [f"  - \"{v['title']}\" ({v['score_overall']:.1f}/10)"
                     for v in videos[:5]]
            sections.append("Known high-scoring videos:\n" + "\n".join(lines))

        # User preferences
        prefs = self.get_user_preferences(goal)
        if prefs:
            lines = [f"  - {p}" for p in prefs[:5]]
            sections.append("User preferences:\n" + "\n".join(lines))

        # Channels to avoid
        avoid = self.get_channels_to_avoid(goal)
        if avoid:
            sections.append("Channels to AVOID: " + ", ".join(avoid[:5]))

        # Graph-based related topics
        related = self.get_related_topics(goal)
        if related:
            sections.append("Related topics: " + ", ".join(related[:10]))

        # Graph-based channel discovery
        graph_channels = self.get_channels_for_topic(goal)
        if graph_channels:
            sections.append("Graph-connected channels: " + ", ".join(graph_channels[:5]))

        result = "\n\n".join(sections)
        if len(result) > max_chars:
            result = result[:max_chars] + "\n... (truncated)"
        return result

    # ── Lifecycle ────────────────────────────────────────────────────

    @abstractmethod
    def close(self) -> None:
        """Release resources (close DB connections, etc.)."""