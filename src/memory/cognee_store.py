"""Cognee-backed knowledge store — replaces SQLite + embeddings + NetworkX.

Implements the same BaseKnowledgeStore interface so agent.py needs no changes
beyond swapping the constructor. All cognee calls are async; this module bridges
them to the sync interface via a single dedicated background event loop thread.

Using a persistent event loop thread (instead of asyncio.run() per call) ensures
cognee's internal asyncio locks are always bound to the same loop, preventing
the "Lock is bound to a different event loop" error that occurs when LangGraph
runs the @entrypoint function from a thread on its own event loop.

Configuration (set in .env with USE_COGNEE=true):
    LLM_PROVIDER=custom
    LLM_MODEL=groq/llama-3.3-70b-versatile
    LLM_API_KEY=<groq_key>
    GROQ_API_KEY=<groq_key>
    EMBEDDING_PROVIDER=fastembed
    EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
    EMBEDDING_DIMENSIONS=384
    DB_PROVIDER=sqlite
    VECTOR_DB_PROVIDER=lancedb
    GRAPH_DATABASE_PROVIDER=kuzu
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import os
import threading
import structlog

from src.memory.base_store import BaseKnowledgeStore
from src.models.schemas import VideoCandidate, VideoScore

log = structlog.get_logger()


class _CogneeLoopThread(threading.Thread):
    """Dedicated daemon thread running a persistent asyncio event loop.

    All cognee coroutines are submitted here via run_coroutine_threadsafe(),
    ensuring they always execute on the same event loop — no lock binding issues.
    """

    def __init__(self):
        super().__init__(daemon=True, name="cognee-loop")
        self.loop = asyncio.new_event_loop()
        self._ready = threading.Event()
        self.start()
        self._ready.wait()

    def run(self):
        asyncio.set_event_loop(self.loop)
        self._ready.set()
        self.loop.run_forever()

    def submit(self, coro, timeout: float = 30.0):
        future = asyncio.run_coroutine_threadsafe(coro, self.loop)
        return future.result(timeout=timeout)


_loop_thread: _CogneeLoopThread | None = None
_loop_thread_lock = threading.Lock()


def _get_loop_thread() -> _CogneeLoopThread:
    global _loop_thread
    with _loop_thread_lock:
        if _loop_thread is None or not _loop_thread.is_alive():
            _loop_thread = _CogneeLoopThread()
        return _loop_thread


def _run(coro, timeout: float = 30.0):
    """Submit a coroutine to the dedicated cognee event loop and wait for result."""
    return _get_loop_thread().submit(coro, timeout=timeout)


def _video_to_text(
    video: VideoCandidate,
    score: VideoScore,
    strategy: str,
    goal_type: str,
) -> str:
    """Serialize a VideoCandidate to a text document for cognee.add()."""
    return (
        f"YouTube Video: {video.title}\n"
        f"Channel: {video.channel_name} (ID: {video.channel_id})\n"
        f"Score: {score.overall:.1f}/10 "
        f"(relevance={score.relevance}, freshness={score.freshness}, "
        f"production={score.production}, uniqueness={score.uniqueness}, "
        f"authority={score.authority})\n"
        f"Views: {video.view_count:,} | Likes: {video.like_count:,} | "
        f"Duration: {video.duration_seconds}s\n"
        f"Published: {video.published_at}\n"
        f"Tags: {', '.join(video.tags[:10])}\n"
        f"Description: {video.description[:300]}\n"
        f"Found via strategy: {strategy}\n"
        f"Goal type: {goal_type}\n"
    )


class CogneeKnowledgeStore(BaseKnowledgeStore):
    """Knowledge store backed by Cognee (knowledge graph + vector DB).

    Replaces SQLiteKnowledgeStore. Same interface, richer semantic retrieval.

    Key differences from SQLiteKnowledgeStore:
    - store_video() defers cognify() until batch_size threshold or close()
    - Semantic search uses cognee's graph-completion, not cosine similarity
    - No separate EmbeddingManager or KnowledgeGraph needed
    """

    def __init__(
        self,
        groq_api_key: str,
        data_root: str = ".cognee_db",
        cognify_batch_size: int = 5,
    ):
        self._groq_api_key = groq_api_key
        self._data_root = os.path.abspath(data_root)
        self._cognify_batch_size = cognify_batch_size
        self._pending_cognify = 0
        self._initialized = False

        self._setup_env()
        self._init_cognee()
        log.info("cognee_store.init", data_root=self._data_root)

    def _setup_env(self) -> None:
        """Configure cognee's LLM/embedding settings without polluting project env vars.

        Problem: cognee reads LLM_PROVIDER/LLM_MODEL from env, but so does the
        project's Settings (src/config.py). If we set LLM_MODEL=groq/llama-3.3-70b-versatile,
        the planner node picks it up and sends the groq/ prefix to Groq's API → 404.

        Solution:
        1. Import cognee (triggers its load_dotenv(override=True))
        2. Set env overrides including LLM_MODEL=groq/llama-3.3-70b-versatile
        3. Clear cognee's lru_cache so it re-reads our values
        4. Force cognee to cache its config by calling get_llm_config() NOW
        5. Restore LLM_MODEL to original value — cognee's config is already locked in cache
        """
        import cognee  # noqa: F401 — triggers cognee's load_dotenv(override=True)

        # Save original LLM_MODEL so we can restore it after cognee caches its config
        original_llm_model = os.environ.get("LLM_MODEL", "llama-3.3-70b-versatile")

        # Set cognee overrides
        os.environ["LLM_PROVIDER"] = "custom"
        os.environ["LLM_MODEL"] = "groq/llama-3.3-70b-versatile"
        os.environ["LLM_API_KEY"] = self._groq_api_key
        os.environ["GROQ_API_KEY"] = self._groq_api_key
        os.environ["LLM_MAX_COMPLETION_TOKENS"] = "4096"
        os.environ["EMBEDDING_PROVIDER"] = "fastembed"
        os.environ["EMBEDDING_MODEL"] = "BAAI/bge-small-en-v1.5"
        os.environ["EMBEDDING_DIMENSIONS"] = "384"
        os.environ["DB_PROVIDER"] = "sqlite"
        os.environ["VECTOR_DB_PROVIDER"] = "lancedb"
        os.environ["GRAPH_DATABASE_PROVIDER"] = "kuzu"
        os.environ["DATA_ROOT_DIRECTORY"] = self._data_root
        os.environ["COGNEE_SKIP_CONNECTION_TEST"] = "true"
        os.environ["ENABLE_BACKEND_ACCESS_CONTROL"] = "false"

        # Clear cognee's lru_cache so it re-reads our overrides
        from cognee.infrastructure.llm.config import get_llm_config
        from cognee.infrastructure.databases.vector.embeddings.config import get_embedding_config
        from cognee.infrastructure.databases.vector.embeddings.get_embedding_engine import create_embedding_engine
        get_llm_config.cache_clear()
        get_embedding_config.cache_clear()
        create_embedding_engine.cache_clear()

        # Force cognee to cache its config NOW (while LLM_MODEL=groq/... is set)
        get_llm_config()
        get_embedding_config()

        # Restore LLM_MODEL so the project's planner still gets the bare model name
        os.environ["LLM_MODEL"] = original_llm_model

    def _init_cognee(self) -> None:
        """Initialize cognee storage. Only prune on fresh install (no existing DB)."""
        import cognee
        db_path = os.path.join(self._data_root, "cognee_db")
        is_fresh = not os.path.exists(db_path)
        if is_fresh:
            _run(cognee.prune.prune_system(metadata=True))
            log.info("cognee_store.fresh_init")
        self._initialized = True
        log.info("cognee_store.ready")

    # ── Async helpers ────────────────────────────────────────────────────

    async def _add(self, text: str, dataset: str) -> None:
        import cognee
        await cognee.add(text, dataset_name=dataset)

    async def _cognify(self) -> None:
        import cognee
        await cognee.cognify()

    async def _search(self, query: str, search_type_name: str) -> list:
        import cognee
        from cognee.modules.search.types import SearchType
        stype = getattr(SearchType, search_type_name, SearchType.CHUNKS)
        try:
            return await cognee.search(query, query_type=stype) or []
        except Exception as e:
            log.warning("cognee_store.search_failed", query=query, error=str(e))
            return []

    def _safe_search(self, query: str, search_type_name: str, timeout: float = 15.0) -> list:
        """Search with timeout protection — returns [] on timeout or error."""
        try:
            return _run(self._search(query, search_type_name), timeout=timeout)
        except concurrent.futures.TimeoutError:
            log.warning("cognee_store.search_timeout", query=query, timeout=timeout)
            return []
        except Exception as e:
            log.warning("cognee_store.search_error", query=query, error=str(e))
            return []

    # ── Internal batch management ────────────────────────────────────────

    def _queue_cognify(self) -> None:
        """Increment pending counter; run cognify when batch threshold is hit."""
        self._pending_cognify += 1
        if self._pending_cognify >= self._cognify_batch_size:
            try:
                _run(self._cognify())
                self._pending_cognify = 0
                log.info("cognee_store.cognify_batch_done")
            except Exception as e:
                log.warning("cognee_store.cognify_failed", error=str(e))

    def _flush(self) -> None:
        """Run cognify if there are any pending adds."""
        if self._pending_cognify > 0:
            try:
                _run(self._cognify())
                self._pending_cognify = 0
                log.info("cognee_store.cognify_flush_done")
            except Exception as e:
                log.warning("cognee_store.cognify_flush_failed", error=str(e))

    # ── Write operations ─────────────────────────────────────────────────

    def store_video(
        self,
        video: VideoCandidate,
        score: VideoScore,
        strategy: str,
        goal_type: str,
    ) -> None:
        text = _video_to_text(video, score, strategy, goal_type)
        try:
            _run(self._add(text, "youtube_videos"))
            self._queue_cognify()
        except Exception as e:
            log.warning("cognee_store.store_video_failed", video_id=video.video_id, error=str(e))

    def store_channel_reputation(
        self, channel_id: str, channel_name: str, topic: str, score: float
    ) -> None:
        text = (
            f"YouTube Channel: {channel_name}\n"
            f"Channel ID: {channel_id}\n"
            f"Topic: {topic}\n"
            f"Average Score: {score:.1f}/10\n"
        )
        try:
            _run(self._add(text, "youtube_channels"))
            self._queue_cognify()
        except Exception as e:
            log.warning("cognee_store.store_channel_failed", channel_id=channel_id, error=str(e))

    def store_strategy_result(
        self, goal_keywords: str, strategy: str, satisfaction: int
    ) -> None:
        text = (
            f"Search Strategy Result\n"
            f"Goal: {goal_keywords}\n"
            f"Strategy: {strategy}\n"
            f"Satisfaction score: {satisfaction}/10\n"
        )
        try:
            _run(self._add(text, "search_strategies"))
            self._queue_cognify()
        except Exception as e:
            log.warning("cognee_store.store_strategy_failed", error=str(e))

    def store_preference(
        self, preference: str, context: str, reason: str = ""
    ) -> None:
        text = (
            f"User Preference: {preference}\n"
            f"Context: {context}\n"
            f"Reason: {reason}\n"
        )
        try:
            _run(self._add(text, "user_preferences"))
            self._queue_cognify()
        except Exception as e:
            log.warning("cognee_store.store_preference_failed", error=str(e))

    def store_negative_signal(
        self, channel_id: str, topic: str, reason: str = ""
    ) -> None:
        text = (
            f"Channel to Avoid\n"
            f"Channel ID: {channel_id}\n"
            f"Topic: {topic}\n"
            f"Reason: {reason}\n"
        )
        try:
            _run(self._add(text, "negative_signals"))
            self._queue_cognify()
        except Exception as e:
            log.warning("cognee_store.store_negative_failed", error=str(e))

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
        text = (
            f"Search Session: {session_id}\n"
            f"Goal: {goal}\n"
            f"Goal type: {goal_type}\n"
            f"Strategy used: {strategy_used}\n"
            f"Iterations: {iterations_used}\n"
            f"Satisfaction: {final_satisfaction}/10\n"
            f"Total candidates: {total_candidates}\n"
            f"Videos returned: {videos_returned}\n"
        )
        try:
            _run(self._add(text, "search_sessions"))
        except Exception as e:
            log.warning("cognee_store.store_session_failed", error=str(e))

    # ── Read operations ──────────────────────────────────────────────────

    def get_known_channels(
        self, topic: str, min_score: float = 6.0, limit: int = 10
    ) -> list[dict]:
        self._flush()
        results = self._safe_search(
            f"good YouTube channels for {topic} with high scores",
            "GRAPH_COMPLETION",
        )
        channels = []
        for r in results[:limit]:
            text = str(r)
            if "Channel" in text or "channel" in text:
                channels.append({
                    "channel_name": _extract_field(text, "Channel:"),
                    "channel_id": _extract_field(text, "Channel ID:"),
                    "avg_score": _extract_float(text, "Score:"),
                    "times_seen": 1,
                })
        return [c for c in channels if c.get("channel_name")]

    def get_best_strategy(self, goal_type: str) -> str | None:
        self._flush()
        results = self._safe_search(
            f"best search strategy for finding videos about {goal_type}",
            "CHUNKS",
        )
        for r in results:
            text = str(r)
            if "Strategy:" in text and "Satisfaction" in text:
                strategy = _extract_field(text, "Strategy:")
                if strategy:
                    return strategy
        return None

    def get_user_preferences(self, context: str) -> list[str]:
        self._flush()
        results = self._safe_search(
            f"user preferences for {context}",
            "CHUNKS",
        )
        prefs = []
        for r in results:
            text = str(r)
            if "User Preference:" in text:
                pref = _extract_field(text, "User Preference:")
                if pref:
                    prefs.append(pref)
        return prefs

    def get_known_videos(
        self, topic: str, min_score: float = 6.0, limit: int = 20
    ) -> list[dict]:
        self._flush()
        results = self._safe_search(
            f"high quality YouTube videos about {topic}",
            "GRAPH_COMPLETION",
        )
        videos = []
        for r in results[:limit]:
            text = str(r)
            if "YouTube Video:" in text:
                videos.append({
                    "title": _extract_field(text, "YouTube Video:"),
                    "channel_name": _extract_field(text, "Channel:"),
                    "score_overall": _extract_float(text, "Score:"),
                    "video_id": "",
                })
        return [v for v in videos if v.get("title")]

    def get_channels_to_avoid(self, topic: str) -> list[str]:
        self._flush()
        results = self._safe_search(
            f"channels to avoid for {topic}",
            "CHUNKS",
        )
        channel_ids = []
        for r in results:
            text = str(r)
            if "Channel to Avoid" in text:
                cid = _extract_field(text, "Channel ID:")
                if cid:
                    channel_ids.append(cid)
        return channel_ids

    # ── Semantic operations ──────────────────────────────────────────────

    def semantic_search_videos(self, query: str, limit: int = 10) -> list[dict]:
        self._flush()
        results = self._safe_search(query, "GRAPH_COMPLETION")
        videos = []
        for r in results[:limit]:
            text = str(r)
            if "YouTube Video:" in text:
                videos.append({
                    "title": _extract_field(text, "YouTube Video:"),
                    "channel_name": _extract_field(text, "Channel:"),
                    "score_overall": _extract_float(text, "Score:"),
                    "similarity": 1.0,
                })
        return videos

    def semantic_search_channels(self, query: str, limit: int = 10) -> list[dict]:
        self._flush()
        results = self._safe_search(query, "GRAPH_COMPLETION")
        channels = []
        for r in results[:limit]:
            text = str(r)
            if "YouTube Channel:" in text or "Channel:" in text:
                channels.append({
                    "channel_name": _extract_field(text, "YouTube Channel:") or _extract_field(text, "Channel:"),
                    "channel_id": _extract_field(text, "Channel ID:"),
                    "avg_score": _extract_float(text, "Score:"),
                    "similarity": 1.0,
                })
        return [c for c in channels if c.get("channel_name")]

    # ── Graph operations ─────────────────────────────────────────────────

    def get_related_topics(self, topic: str) -> list[str]:
        self._flush()
        results = self._safe_search(
            f"topics related to {topic}",
            "GRAPH_COMPLETION",
        )
        topics = []
        for r in results:
            text = str(r)
            # Extract entity names that look like topics
            if hasattr(r, "name"):
                topics.append(r.name)
            elif isinstance(r, dict) and "name" in r:
                topics.append(r["name"])
        return topics[:10]

    def get_channels_for_topic(self, topic: str) -> list[str]:
        self._flush()
        results = self._safe_search(
            f"YouTube channels covering {topic}",
            "GRAPH_COMPLETION",
        )
        names = []
        for r in results:
            text = str(r)
            name = _extract_field(text, "Channel:")
            if name:
                names.append(name)
        return names[:5]

    # ── Lifecycle ────────────────────────────────────────────────────────

    def close(self) -> None:
        self._flush()
        log.info("cognee_store.closed")


# ── Text parsing helpers ──────────────────────────────────────────────────

def _extract_field(text: str, label: str) -> str:
    """Extract the value after a label on the same line."""
    for line in text.splitlines():
        if label in line:
            parts = line.split(label, 1)
            if len(parts) > 1:
                value = parts[1].strip().split("(")[0].strip()
                return value
    return ""


def _extract_float(text: str, label: str) -> float:
    """Extract the first float value after a label."""
    raw = _extract_field(text, label)
    try:
        return float(raw.split("/")[0].strip())
    except (ValueError, IndexError):
        return 0.0
