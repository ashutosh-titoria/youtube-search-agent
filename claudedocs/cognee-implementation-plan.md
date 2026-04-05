# Cognee Knowledge Layer — Implementation Plan

**Branch**: `feat/cognee-knowledge-layer`  
**Date**: 2026-04-06  
**Replaces**: Stage 2 SQLite + sentence-transformers + NetworkX stack  
**Interface contract**: `BaseKnowledgeStore` (unchanged — all agent code stays the same)

---

## 1. Why Cognee

The Stage 2 knowledge layer works but has three limitations:

| Problem | Current approach | Cognee approach |
|---------|-----------------|-----------------|
| Semantic search quality | Cosine similarity over 384-dim MiniLM vectors | Graph-completion + chunk search via LLM-built ontology |
| Knowledge graph | Manual NetworkX with hand-coded edges | Auto-ontology mapped by `cognify()` |
| Query understanding | Keyword normalization + SQL LIKE | Natural language search across entity relationships |

The `BaseKnowledgeStore` seam was designed specifically for this migration.

---

## 2. Architecture Overview

```
Before (Stage 2)                   After (Stage 3 — this branch)
─────────────────────────────      ──────────────────────────────────────────
BaseKnowledgeStore (abstract)      BaseKnowledgeStore (abstract, unchanged)
       │                                  │                    │
SQLiteKnowledgeStore               SQLiteKnowledgeStore   CogneeKnowledgeStore  ← NEW
  ├── sqlite3                         (kept as fallback)    ├── cognee.add()
  ├── EmbeddingManager                                      ├── cognee.cognify()
  │   └── sentence-transformers                             └── cognee.search()
  └── KnowledgeGraph
      └── networkx

agent.py: instantiates one of the two stores based on settings.use_cognee
```

---

## 3. Files to Modify or Create

### 3.1 `src/memory/cognee_store.py` — NEW

Core implementation. Wraps cognee's async API behind sync method signatures
to satisfy `BaseKnowledgeStore` without touching any caller code.

**Full method mapping:**

| `BaseKnowledgeStore` method | Cognee implementation |
|----------------------------|-----------------------|
| `store_video()` | Serialize `VideoCandidate` → text doc → `cognee.add()` → `cognee.cognify()` |
| `store_channel_reputation()` | `cognee.add()` with channel text + `node_type="channel"` tag |
| `store_strategy_result()` | `cognee.add()` with strategy text + `node_type="strategy"` tag |
| `store_preference()` | `cognee.add()` with preference text + `node_type="preference"` tag |
| `store_negative_signal()` | `cognee.add()` with negative signal text + `node_type="negative_signal"` tag |
| `store_session()` | `cognee.add()` with session summary text |
| `get_known_channels()` | `cognee.search(f"good channels for {topic}", SearchType.GRAPH_COMPLETION)` |
| `get_best_strategy()` | `cognee.search(f"best strategy for {goal_type}", SearchType.CHUNKS)` |
| `get_user_preferences()` | `cognee.search(f"user preferences for {context}", SearchType.CHUNKS)` |
| `get_known_videos()` | `cognee.search(f"high quality videos about {topic}", SearchType.GRAPH_COMPLETION)` |
| `get_channels_to_avoid()` | `cognee.search(f"channels to avoid for {topic}", SearchType.CHUNKS)` |
| `semantic_search_videos()` | `cognee.search(query, SearchType.GRAPH_COMPLETION)` |
| `semantic_search_channels()` | `cognee.search(query, SearchType.CHUNKS)` |
| `get_related_topics()` | `cognee.search(f"topics related to {topic}", SearchType.GRAPH_COMPLETION)` |
| `get_channels_for_topic()` | `cognee.search(f"channels covering {topic}", SearchType.GRAPH_COMPLETION)` |
| `close()` | no-op (cognee manages its own connections) |

**Async-to-sync bridge pattern** (used throughout):

```python
import asyncio

def _run(coro):
    """Run an async coroutine from sync context."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # Inside an existing event loop (e.g. Jupyter, some test runners)
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as pool:
                future = pool.submit(asyncio.run, coro)
                return future.result()
        return loop.run_until_complete(coro)
    except RuntimeError:
        return asyncio.run(coro)
```

**Video serialization format** (unstructured text for cognify):

```python
def _video_to_text(video: VideoCandidate, score: VideoScore, strategy: str, goal_type: str) -> str:
    return f"""YouTube Video: {video.title}
Channel: {video.channel_name} (ID: {video.channel_id})
Score: {score.overall:.1f}/10 (relevance={score.relevance}, freshness={score.freshness},
       production={score.production}, uniqueness={score.uniqueness}, authority={score.authority})
Views: {video.view_count:,} | Likes: {video.like_count:,} | Duration: {video.duration_seconds}s
Published: {video.published_at}
Tags: {', '.join(video.tags[:10])}
Description: {video.description[:300]}
Found via strategy: {strategy}
Goal type: {goal_type}
"""
```

**Deferred cognify** — `cognify()` is expensive (LLM call per batch). Run it:
- After `store_video()` if batch size reaches a threshold (e.g. 5 videos)
- Always at the end of a session (`close()` → final `cognify()`)
- Track pending items with an internal counter

```python
class CogneeKnowledgeStore(BaseKnowledgeStore):
    _pending_cognify: int = 0
    _cognify_batch_size: int = 5

    def _maybe_cognify(self):
        self._pending_cognify += 1
        if self._pending_cognify >= self._cognify_batch_size:
            _run(cognee.cognify())
            self._pending_cognify = 0
```

---

### 3.2 `src/config.py` — MODIFY

Add four new settings below the existing knowledge layer block:

```python
# Cognee (Stage 3 knowledge backend)
use_cognee: bool = False
cognee_llm_provider: str = "anthropic"      # provider for cognify() LLM calls
cognee_llm_model: str = "claude-haiku-4-5-20251001"  # cheapest capable model
cognee_db_path: str = ".cognee_db"          # cognee's internal storage dir
```

`claude-haiku-4-5-20251001` is the right choice for `cognify()`: it processes
video text documents into graph triples — correctness matters more than depth,
so the fastest/cheapest Claude model is optimal.

---

### 3.3 `src/agent.py` — MODIFY

Replace the knowledge layer initialization block (~lines 59–90).
Current code:

```python
if settings.enable_knowledge_layer:
    try:
        from src.memory.knowledge_store import SQLiteKnowledgeStore
        from src.memory.knowledge_graph import KnowledgeGraph
        ...
        knowledge = SQLiteKnowledgeStore(...)
```

New code (replace the inner `try` body, keep outer `if` and error handling):

```python
if settings.enable_knowledge_layer:
    try:
        if settings.use_cognee:
            from src.memory.cognee_store import CogneeKnowledgeStore
            knowledge = CogneeKnowledgeStore(
                llm_provider=settings.cognee_llm_provider,
                llm_model=settings.cognee_llm_model,
                db_path=settings.cognee_db_path,
            )
            log.info("agent.cognee_store_init")
        else:
            from src.memory.knowledge_store import SQLiteKnowledgeStore
            from src.memory.knowledge_graph import KnowledgeGraph
            if settings.enable_embeddings:
                from src.memory.embeddings import get_embedding_manager
                embedding_mgr = get_embedding_manager(settings.embedding_model)
            if settings.enable_knowledge_graph:
                graph = KnowledgeGraph(graph_path=settings.knowledge_graph_path)
            knowledge = SQLiteKnowledgeStore(
                db_path=settings.knowledge_db_path,
                embedding_manager=embedding_mgr,
                graph=graph,
            )

        knowledge_context = knowledge.build_planner_context(goal)
        best_strategy = knowledge.get_best_strategy(goal)
        if best_strategy:
            strategy = best_strategy
            log.info("agent.warm_start", strategy=strategy)
        elif knowledge_context:
            log.info("agent.knowledge_loaded", context_len=len(knowledge_context))

    except Exception as e:
        log.warning("agent.knowledge_init_failed", error=str(e))
        knowledge = None
```

No other changes to `agent.py` — all persistence calls at the bottom already
go through `BaseKnowledgeStore` methods.

---

### 3.4 `requirements.txt` — MODIFY

Add after `numpy>=1.24`:

```
cognee>=0.1.0
```

The `cognee-integration-langgraph` package is an alternative but not needed here —
we are wrapping cognee directly rather than using it as LangGraph tools.

---

### 3.5 `.env.example` — MODIFY

Add after `ENABLE_KNOWLEDGE_GRAPH=true`:

```bash
# Cognee backend (Stage 3)
USE_COGNEE=false
COGNEE_LLM_PROVIDER=anthropic
COGNEE_LLM_MODEL=claude-haiku-4-5-20251001
COGNEE_DB_PATH=.cognee_db
```

---

### 3.6 `scripts/migrate_to_cognee.py` — NEW

One-time migration: reads existing `knowledge.db` → formats records as text →
feeds into cognee via `add()` + `cognify()`.

```
Usage:
  python scripts/migrate_to_cognee.py --db knowledge.db

What it does:
  1. Connect to existing SQLite knowledge.db
  2. Read all videos (+ their scores), channels, preferences, negative signals
  3. For each video: format as text doc → cognee.add()
  4. For each channel: format as text doc → cognee.add()
  5. For each preference: format as text doc → cognee.add()
  6. For each negative signal: format as text doc → cognee.add()
  7. Call cognee.cognify() once for the full batch
  8. Print summary: N items migrated, graph stats
```

---

## 4. Cognee Configuration Details

Cognee requires explicit LLM + vector store configuration before use:

```python
import cognee

async def _init_cognee(llm_provider: str, llm_model: str, db_path: str):
    cognee.config.set_llm_provider(llm_provider)
    cognee.config.set_llm_model(llm_model)
    cognee.config.set_db_path(db_path)
    await cognee.prune.prune_system(metadata=True)  # reset on first run only
```

This must be called once during `CogneeKnowledgeStore.__init__()`.

**Required environment variable** (cognee reads it directly):  
`ANTHROPIC_API_KEY` — already present in `.env` for the existing LLM usage.

---

## 5. Search Type Selection

Cognee exposes multiple `SearchType` values. The right one depends on the query:

| Query type | `SearchType` | Reason |
|-----------|-------------|--------|
| "good channels for wildlife" | `GRAPH_COMPLETION` | Needs entity traversal |
| "high quality videos about drones" | `GRAPH_COMPLETION` | Needs entity + score reasoning |
| "best strategy for tutorials" | `CHUNKS` | Direct fact retrieval |
| "user preferences for tech" | `CHUNKS` | Direct fact retrieval |
| "channels to avoid for topic" | `CHUNKS` | Direct fact retrieval |
| "topics related to wildlife" | `GRAPH_COMPLETION` | Needs relationship traversal |

---

## 6. Result Parsing

Cognee `search()` returns a list of result objects. We need to extract structured
data that matches what `BaseKnowledgeStore` callers expect (e.g., `list[dict]`
with keys like `channel_name`, `avg_score`, `times_seen`).

Strategy: parse the text of each result back into a dict using simple string
extraction. If parsing fails, return partial data — never raise.

```python
def _parse_channel_results(results) -> list[dict]:
    channels = []
    for r in results:
        text = str(r)
        # Extract structured fields from serialized text
        channel = {}
        for line in text.splitlines():
            if line.startswith("Channel:"):
                channel["channel_name"] = line.split(":", 1)[1].strip()
            elif line.startswith("Score:"):
                try:
                    channel["avg_score"] = float(line.split(":")[1].split("/")[0].strip())
                except ValueError:
                    channel["avg_score"] = 0.0
        if channel.get("channel_name"):
            channel.setdefault("times_seen", 1)
            channel.setdefault("channel_id", "")
            channels.append(channel)
    return channels
```

---

## 7. Known Risks and Mitigations

| Risk | Mitigation |
|------|-----------|
| `cognify()` is slow (LLM call per batch) | Batch writes; call cognify lazily at batch boundary or session end |
| `cognify()` costs money (Anthropic API) | Use `claude-haiku-4-5-20251001`; only called on store, not on search |
| Async-only API in sync context | `_run()` helper with ThreadPoolExecutor fallback for running loops |
| Cognee search returns unstructured text | Result parser extracts fields; partial data is fine, never raises |
| Cognee search latency (~500ms–2s) | Only called once before loop (warm start) — not in hot path |
| Cognee API changes between versions | Pin `cognee>=0.1.0,<0.2.0` in requirements.txt |

---

## 8. What Does NOT Change

These files are completely untouched:

- `src/memory/base_store.py` — the interface contract
- `src/memory/knowledge_store.py` — SQLite fallback (stays default)
- `src/memory/knowledge_graph.py` — NetworkX (stays as SQLite's graph)
- `src/memory/embeddings.py` — sentence-transformers (stays for SQLite)
- `src/memory/user_profile.py`
- All nodes: `planner`, `searcher`, `filter`, `evaluator`, `reflector`, `composer`
- `src/models/schemas.py`
- `src/models/prompts.py`
- `src/tools/`
- `main.py`

---

## 9. Implementation Order

1. `requirements.txt` — add cognee dep
2. `src/config.py` — add 4 new settings
3. `.env.example` — add 4 new env vars
4. `src/memory/cognee_store.py` — full implementation
5. `src/agent.py` — swap initialization block
6. `scripts/migrate_to_cognee.py` — migration utility
7. Manual test: `USE_COGNEE=false python main.py "drone racing tips"` (SQLite path unchanged)
8. Manual test: `USE_COGNEE=true python main.py "drone racing tips"` (cognee path)

---

## 10. Enabling Cognee

After implementation, to switch backends:

```bash
# .env
USE_COGNEE=true
COGNEE_LLM_PROVIDER=anthropic
COGNEE_LLM_MODEL=claude-haiku-4-5-20251001
ANTHROPIC_API_KEY=sk-ant-...   # already required for planner
```

To migrate existing data:

```bash
python scripts/migrate_to_cognee.py --db knowledge.db
```

To revert to SQLite at any time:

```bash
# .env
USE_COGNEE=false
```
