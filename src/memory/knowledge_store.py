"""SQLite-backed knowledge store with embedding support and graph composition.

Persists videos, channels, strategies, preferences, and negative signals
across agent restarts. Supports semantic search via local embeddings.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

import numpy as np
import structlog

from src.memory.base_store import BaseKnowledgeStore
from src.memory.embeddings import EmbeddingManager
from src.memory.knowledge_graph import KnowledgeGraph
from src.models.schemas import VideoCandidate, VideoScore

log = structlog.get_logger()

# Stopwords for goal normalization
_STOPWORDS = frozenset(
    "a an the in on of for to and or but is it this that with from by at as".split()
)


def _normalize_goal(goal: str) -> str:
    """Normalize a goal string into a stable key for strategy lookup.

    'raw India wildlife expedition footage' → 'expedition footage india raw wildlife'
    """
    words = goal.lower().split()
    meaningful = sorted(w for w in words if w not in _STOPWORDS and len(w) > 1)
    return " ".join(meaningful[:8])  # cap at 8 words


class SQLiteKnowledgeStore(BaseKnowledgeStore):
    """Knowledge store backed by SQLite with optional embeddings and graph."""

    def __init__(
        self,
        db_path: str = "knowledge.db",
        embedding_manager: EmbeddingManager | None = None,
        graph: KnowledgeGraph | None = None,
    ):
        self.db_path = db_path
        self.embeddings = embedding_manager
        self.graph = graph
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.row_factory = sqlite3.Row
        self._ensure_schema()
        log.info("knowledge_store.init", db=db_path, embeddings=bool(embedding_manager), graph=bool(graph))

    def _ensure_schema(self) -> None:
        cur = self.conn.cursor()
        cur.executescript("""
            CREATE TABLE IF NOT EXISTS videos (
                video_id         TEXT PRIMARY KEY,
                title            TEXT NOT NULL,
                channel_id       TEXT NOT NULL,
                channel_name     TEXT NOT NULL,
                description      TEXT DEFAULT '',
                view_count       INTEGER DEFAULT 0,
                like_count       INTEGER DEFAULT 0,
                duration_seconds INTEGER DEFAULT 0,
                published_at     TEXT DEFAULT '',
                tags             TEXT DEFAULT '[]',
                score_overall    REAL,
                score_relevance  INTEGER,
                score_freshness  INTEGER,
                score_production INTEGER,
                score_uniqueness INTEGER,
                score_authority  INTEGER,
                found_via_strategy TEXT,
                goal_type        TEXT,
                embedding        BLOB,
                found_at         TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS channels (
                channel_id   TEXT NOT NULL,
                channel_name TEXT NOT NULL,
                topic        TEXT NOT NULL,
                avg_score    REAL DEFAULT 0.0,
                total_score  REAL DEFAULT 0.0,
                times_seen   INTEGER DEFAULT 0,
                best_video_id TEXT,
                embedding    BLOB,
                last_seen_at TEXT DEFAULT (datetime('now')),
                PRIMARY KEY (channel_id, topic)
            );

            CREATE TABLE IF NOT EXISTS strategies (
                goal_keywords      TEXT NOT NULL,
                strategy           TEXT NOT NULL,
                avg_satisfaction   REAL DEFAULT 0.0,
                total_satisfaction REAL DEFAULT 0.0,
                times_used         INTEGER DEFAULT 0,
                last_used_at       TEXT DEFAULT (datetime('now')),
                PRIMARY KEY (goal_keywords, strategy)
            );

            CREATE TABLE IF NOT EXISTS preferences (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                preference TEXT NOT NULL,
                context    TEXT NOT NULL,
                reason     TEXT DEFAULT '',
                embedding  BLOB,
                created_at TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS negative_signals (
                channel_id TEXT NOT NULL,
                topic      TEXT NOT NULL,
                reason     TEXT DEFAULT '',
                times_seen INTEGER DEFAULT 1,
                created_at TEXT DEFAULT (datetime('now')),
                PRIMARY KEY (channel_id, topic)
            );

            CREATE TABLE IF NOT EXISTS search_sessions (
                session_id      TEXT PRIMARY KEY,
                goal            TEXT NOT NULL,
                goal_type       TEXT,
                strategy_used   TEXT,
                iterations_used INTEGER,
                final_satisfaction INTEGER,
                total_candidates INTEGER,
                videos_returned INTEGER,
                started_at      TEXT DEFAULT (datetime('now')),
                completed_at    TEXT
            );
        """)
        self.conn.commit()

    # ── Write operations ─────────────────────────────────────────────

    def store_video(
        self,
        video: VideoCandidate,
        score: VideoScore,
        strategy: str,
        goal_type: str,
    ) -> None:
        embedding_blob = None
        if self.embeddings:
            text = f"{video.title} {video.description[:200]}"
            emb = self.embeddings.embed(text)
            embedding_blob = self.embeddings.to_bytes(emb)

        self.conn.execute(
            """INSERT OR REPLACE INTO videos
               (video_id, title, channel_id, channel_name, description,
                view_count, like_count, duration_seconds, published_at, tags,
                score_overall, score_relevance, score_freshness, score_production,
                score_uniqueness, score_authority,
                found_via_strategy, goal_type, embedding)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                video.video_id, video.title, video.channel_id, video.channel_name,
                video.description[:500], video.view_count, video.like_count,
                video.duration_seconds, video.published_at,
                json.dumps(video.tags[:10]),
                score.overall, score.relevance, score.freshness, score.production,
                score.uniqueness, score.authority,
                strategy, _normalize_goal(goal_type), embedding_blob,
            ),
        )
        self.conn.commit()

        # Also update channel reputation
        self.store_channel_reputation(
            video.channel_id, video.channel_name,
            _normalize_goal(goal_type), score.overall,
        )

    def store_channel_reputation(
        self, channel_id: str, channel_name: str, topic: str, score: float
    ) -> None:
        self.conn.execute(
            """INSERT INTO channels (channel_id, channel_name, topic, avg_score, total_score, times_seen)
               VALUES (?, ?, ?, ?, ?, 1)
               ON CONFLICT(channel_id, topic) DO UPDATE SET
                 total_score = total_score + excluded.total_score,
                 times_seen = times_seen + 1,
                 avg_score = (total_score + excluded.total_score) / (times_seen + 1),
                 channel_name = excluded.channel_name,
                 last_seen_at = datetime('now')""",
            (channel_id, channel_name, topic, score, score),
        )
        self.conn.commit()

    def store_strategy_result(
        self, goal_keywords: str, strategy: str, satisfaction: int
    ) -> None:
        goal_key = _normalize_goal(goal_keywords)
        self.conn.execute(
            """INSERT INTO strategies (goal_keywords, strategy, avg_satisfaction, total_satisfaction, times_used)
               VALUES (?, ?, ?, ?, 1)
               ON CONFLICT(goal_keywords, strategy) DO UPDATE SET
                 total_satisfaction = total_satisfaction + excluded.total_satisfaction,
                 times_used = times_used + 1,
                 avg_satisfaction = (total_satisfaction + excluded.total_satisfaction) / (times_used + 1),
                 last_used_at = datetime('now')""",
            (goal_key, strategy, float(satisfaction), float(satisfaction)),
        )
        self.conn.commit()

    def store_preference(
        self, preference: str, context: str, reason: str = ""
    ) -> None:
        embedding_blob = None
        if self.embeddings:
            emb = self.embeddings.embed(f"{preference} {context}")
            embedding_blob = self.embeddings.to_bytes(emb)

        self.conn.execute(
            "INSERT INTO preferences (preference, context, reason, embedding) VALUES (?, ?, ?, ?)",
            (preference, context, reason, embedding_blob),
        )
        self.conn.commit()

    def store_negative_signal(
        self, channel_id: str, topic: str, reason: str = ""
    ) -> None:
        self.conn.execute(
            """INSERT INTO negative_signals (channel_id, topic, reason)
               VALUES (?, ?, ?)
               ON CONFLICT(channel_id, topic) DO UPDATE SET
                 times_seen = times_seen + 1,
                 reason = excluded.reason""",
            (channel_id, _normalize_goal(topic), reason),
        )
        self.conn.commit()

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
        self.conn.execute(
            """INSERT OR REPLACE INTO search_sessions
               (session_id, goal, goal_type, strategy_used, iterations_used,
                final_satisfaction, total_candidates, videos_returned, completed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))""",
            (
                session_id, goal, _normalize_goal(goal_type), strategy_used,
                iterations_used, final_satisfaction, total_candidates, videos_returned,
            ),
        )
        self.conn.commit()

    # ── Read operations ──────────────────────────────────────────────

    def get_known_channels(
        self, topic: str, min_score: float = 6.0, limit: int = 10
    ) -> list[dict]:
        goal_key = _normalize_goal(topic)
        words = goal_key.split()
        if not words:
            return []

        # Match any word from the normalized goal
        conditions = " OR ".join(["topic LIKE ?"] * len(words))
        params = [f"%{w}%" for w in words]
        params.extend([min_score, limit])

        rows = self.conn.execute(
            f"""SELECT channel_id, channel_name, topic, avg_score, times_seen
                FROM channels
                WHERE ({conditions}) AND avg_score >= ?
                AND last_seen_at > datetime('now', '-90 days')
                ORDER BY avg_score DESC LIMIT ?""",
            params,
        ).fetchall()

        return [dict(r) for r in rows]

    def get_best_strategy(self, goal_type: str) -> str | None:
        goal_key = _normalize_goal(goal_type)
        words = goal_key.split()
        if not words:
            return None

        conditions = " OR ".join(["goal_keywords LIKE ?"] * len(words))
        params = [f"%{w}%" for w in words]

        row = self.conn.execute(
            f"""SELECT strategy, avg_satisfaction
                FROM strategies
                WHERE ({conditions}) AND times_used >= 1
                ORDER BY avg_satisfaction DESC LIMIT 1""",
            params,
        ).fetchone()

        return row["strategy"] if row else None

    def get_user_preferences(self, context: str) -> list[str]:
        rows = self.conn.execute(
            "SELECT preference FROM preferences ORDER BY created_at DESC LIMIT 20"
        ).fetchall()
        return [r["preference"] for r in rows]

    def get_known_videos(
        self, topic: str, min_score: float = 6.0, limit: int = 20
    ) -> list[dict]:
        goal_key = _normalize_goal(topic)
        words = goal_key.split()
        if not words:
            return []

        conditions = " OR ".join(
            ["title LIKE ? OR goal_type LIKE ?"] * len(words)
        )
        params = []
        for w in words:
            params.extend([f"%{w}%", f"%{w}%"])
        params.extend([min_score, limit])

        rows = self.conn.execute(
            f"""SELECT video_id, title, channel_name, score_overall, view_count
                FROM videos
                WHERE ({conditions}) AND score_overall >= ?
                ORDER BY score_overall DESC LIMIT ?""",
            params,
        ).fetchall()

        return [dict(r) for r in rows]

    def get_channels_to_avoid(self, topic: str) -> list[str]:
        goal_key = _normalize_goal(topic)
        words = goal_key.split()
        if not words:
            return []

        conditions = " OR ".join(["topic LIKE ?"] * len(words))
        params = [f"%{w}%" for w in words]

        rows = self.conn.execute(
            f"""SELECT DISTINCT channel_id
                FROM negative_signals
                WHERE ({conditions}) AND times_seen >= 2""",
            params,
        ).fetchall()

        return [r["channel_id"] for r in rows]

    # ── Semantic operations ──────────────────────────────────────────

    def semantic_search_videos(self, query: str, limit: int = 10) -> list[dict]:
        if not self.embeddings:
            return []

        query_emb = self.embeddings.embed(query)

        rows = self.conn.execute(
            "SELECT video_id, title, channel_name, score_overall, embedding FROM videos WHERE embedding IS NOT NULL"
        ).fetchall()

        if not rows:
            return []

        # Build corpus matrix and compute similarities
        ids = []
        corpus = []
        metadata = []
        for r in rows:
            emb = self.embeddings.from_bytes(r["embedding"])
            corpus.append(emb)
            ids.append(r["video_id"])
            metadata.append({
                "video_id": r["video_id"],
                "title": r["title"],
                "channel_name": r["channel_name"],
                "score_overall": r["score_overall"],
            })

        corpus_matrix = np.array(corpus, dtype=np.float32)
        similarities = self.embeddings.cosine_similarity_matrix(query_emb, corpus_matrix)

        # Sort by similarity, return top-N
        top_indices = np.argsort(similarities)[::-1][:limit]
        return [
            {**metadata[i], "similarity": float(similarities[i])}
            for i in top_indices
            if similarities[i] > 0.3  # minimum relevance
        ]

    def semantic_search_channels(self, query: str, limit: int = 10) -> list[dict]:
        if not self.embeddings:
            return []

        query_emb = self.embeddings.embed(query)

        rows = self.conn.execute(
            "SELECT channel_id, channel_name, topic, avg_score, embedding FROM channels WHERE embedding IS NOT NULL"
        ).fetchall()

        if not rows:
            return []

        corpus = []
        metadata = []
        for r in rows:
            emb = self.embeddings.from_bytes(r["embedding"])
            corpus.append(emb)
            metadata.append({
                "channel_id": r["channel_id"],
                "channel_name": r["channel_name"],
                "topic": r["topic"],
                "avg_score": r["avg_score"],
            })

        corpus_matrix = np.array(corpus, dtype=np.float32)
        similarities = self.embeddings.cosine_similarity_matrix(query_emb, corpus_matrix)

        top_indices = np.argsort(similarities)[::-1][:limit]
        return [
            {**metadata[i], "similarity": float(similarities[i])}
            for i in top_indices
            if similarities[i] > 0.3
        ]

    def is_semantically_similar(
        self, title_a: str, title_b: str, threshold: float = 0.85
    ) -> bool:
        if not self.embeddings:
            return False
        emb_a = self.embeddings.embed(title_a)
        emb_b = self.embeddings.embed(title_b)
        return self.embeddings.cosine_similarity(emb_a, emb_b) >= threshold

    # ── Graph operations (delegated to composed KnowledgeGraph) ──────

    def get_channels_for_topic(self, topic: str) -> list[str]:
        if self.graph:
            return self.graph.get_channels_for_topic(topic)
        return []

    def get_related_topics(self, topic: str) -> list[str]:
        if self.graph:
            return self.graph.get_related_topics(topic)
        return []

    # ── Lifecycle ────────────────────────────────────────────────────

    def close(self) -> None:
        self.conn.close()
        log.info("knowledge_store.closed")