"""Long-term user taste learning via LangGraph InMemoryStore.

Stores user preferences that persist across search sessions, enabling
the agent to learn what a user likes/dislikes over time.
"""
from __future__ import annotations

from uuid import uuid4

import structlog
from langgraph.store.memory import InMemoryStore

log = structlog.get_logger()

# Module-level store — persists for the process lifetime.
# In production, swap for PostgresStore or MongoDBStore.
_store = InMemoryStore()


def get_store() -> InMemoryStore:
    return _store


class UserProfile:
    """Manages taste preferences for a single user."""

    def __init__(self, user_id: str, store: InMemoryStore | None = None):
        self.user_id = user_id
        self.store = store or _store
        self.namespace = ("user", user_id, "preferences")

    def record_preference(self, preference: str, context: str) -> None:
        """Store a learned preference (e.g. 'prefers amateur footage')."""
        key = f"pref_{uuid4().hex[:8]}"
        self.store.put(
            self.namespace,
            key=key,
            value={"preference": preference, "context": context},
        )
        log.info("profile.recorded", user=self.user_id, preference=preference)

    def record_liked_video(self, video_id: str, title: str, reason: str) -> None:
        """Store a positive signal about a video."""
        key = f"liked_{video_id}"
        self.store.put(
            ("user", self.user_id, "liked"),
            key=key,
            value={"video_id": video_id, "title": title, "reason": reason},
        )

    def record_disliked_video(self, video_id: str, title: str, reason: str) -> None:
        """Store a negative signal about a video."""
        key = f"disliked_{video_id}"
        self.store.put(
            ("user", self.user_id, "disliked"),
            key=key,
            value={"video_id": video_id, "title": title, "reason": reason},
        )

    def get_preferences(self) -> list[str]:
        """Retrieve all stored preferences for this user."""
        items = self.store.search(self.namespace)
        return [item.value["preference"] for item in items]

    def get_preference_context(self) -> str:
        """Build a natural-language summary of user preferences for prompts."""
        prefs = self.get_preferences()
        if not prefs:
            return "No known preferences yet."
        return "Known user preferences:\n" + "\n".join(f"- {p}" for p in prefs)
