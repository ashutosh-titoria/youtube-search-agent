# Stage 2 Implementation Plan: Knowledge Layer with Embeddings & Graph

**Date**: 2026-03-29
**Status**: Ready for Implementation
**Scope**: Persistent knowledge store + local embeddings + semantic dedup + NetworkX knowledge graph
**Cost**: Zero (all local, no API calls for memory operations)

---

## Table of Contents

1. [Overview](#1-overview)
2. [What Changes for the User](#2-what-changes-for-the-user)
3. [New Files](#3-new-files)
4. [Modified Files](#4-modified-files)
5. [SQLite Schema](#5-sqlite-schema)
6. [NetworkX Graph Design](#6-networkx-graph-design)
7. [Embedding Pipeline](#7-embedding-pipeline)
8. [Agent Integration Data Flow](#8-agent-integration-data-flow)
9. [Implementation Order](#9-implementation-order)
10. [Testing Strategy](#10-testing-strategy)
11. [Cognee Migration Path (Stage 3)](#11-cognee-migration-path)
12. [Risk Analysis](#12-risk-analysis)

---

## 1. Overview

### What We're Building

A persistent knowledge layer that makes the agent **smarter with every search**. After 20 searches, the agent starts warm instead of cold — it knows which channels are good, which strategies work, and what the user prefers.

### Components

| Component | Technology | Purpose |
|-----------|-----------|---------|
| **Persistent Store** | SQLite (stdlib) | Stores videos, channels, strategies, preferences across restarts |
| **Local Embeddings** | sentence-transformers (all-MiniLM-L6-v2) | Semantic similarity for dedup and search |
| **Knowledge Graph** | NetworkX (DiGraph) | Relationships: Video→Channel→Topic→Region |
| **Abstract Interface** | Python ABC | Future-proof for Cognee migration |

### What It Does NOT Do

- No external API calls for memory operations (zero cost)
- No server infrastructure (SQLite = single file, NetworkX = JSON file)
- No changes to the core search loop (strictly additive)
- No breaking changes (disable via `ENABLE_KNOWLEDGE_LAYER=false`)

---

## 2. What Changes for the User

### Search #1 (Cold Start — Same as Today)

```
User: "raw India wildlife expedition footage"
Agent: 4 iterations, keyword→channel→filter→niche, ~60 seconds
Result: 5-10 hidden gems, 239 candidates evaluated
→ Knowledge stored: 15 scored videos, 8 channels, 5 topics, "keyword" strategy got 6/10
```

### Search #5 (Warm Start — NEW)

```
User: "tiger photography tips India"
Agent: Consults knowledge graph FIRST
  → Known: "WildIndia Vlogs" covers Indian wildlife (avg score 8.5)
  → Known: "channel" strategy works best for wildlife goals (avg satisfaction 8.2)
  → Known: user prefers amateur footage
  → Graph: "tigers" related to "wildlife" related to "India"
Agent: Starts with "channel" strategy, includes "WildIndia Vlogs" in queries
Result: 1-2 iterations instead of 4, ~15-30 seconds, better results from iteration 1
```

### Search #20 (Hot Start — NEW)

```
User: "Kerala backwater birds"
Agent: Rich knowledge context
  → 8 known channels for Indian wildlife
  → 3 strategies tested for wildlife goals, "channel" wins
  → 47 topics in graph, "birds" → "wildlife" → "India" → "Kerala"
  → User preference profile: amateur, raw, no commentary
Result: Iteration 1 already high quality, may satisfy in a single pass
```

---

## 3. New Files

### 3.1 `src/memory/base_store.py` — Abstract Interface

The contract that all knowledge store implementations must satisfy. This is the seam for Cognee migration.

```python
from abc import ABC, abstractmethod

class BaseKnowledgeStore(ABC):
    """Abstract interface for the agent's knowledge layer.

    Implementations:
    - SQLiteKnowledgeStore (Stage 2) — local, zero cost
    - CogneeKnowledgeStore (Stage 3) — full knowledge graph
    """

    # --- Write operations ---
    @abstractmethod
    def store_video(self, video, score, strategy, goal_type) -> None: ...

    @abstractmethod
    def store_channel_reputation(self, channel_id, name, topic, score) -> None: ...

    @abstractmethod
    def store_strategy_result(self, goal_keywords, strategy, satisfaction) -> None: ...

    @abstractmethod
    def store_preference(self, preference, context, reason) -> None: ...

    # --- Read operations ---
    @abstractmethod
    def get_known_channels(self, topic, min_score=6.0, limit=10) -> list[dict]: ...

    @abstractmethod
    def get_best_strategy(self, goal_type) -> str | None: ...

    @abstractmethod
    def get_user_preferences(self, context) -> list[str]: ...

    @abstractmethod
    def get_known_videos(self, topic, min_score=6.0, limit=20) -> list[dict]: ...

    # --- Semantic operations (default: no-op) ---
    def semantic_search_videos(self, query, limit=10) -> list[dict]:
        return []

    def semantic_search_channels(self, query, limit=10) -> list[dict]:
        return []

    def is_semantically_similar(self, title_a, title_b, threshold=0.85) -> bool:
        return False

    # --- Graph operations (default: no-op) ---
    def get_channels_for_topic(self, topic) -> list[str]:
        return []

    def get_related_topics(self, topic) -> list[str]:
        return []

    # --- Concrete method (shared across implementations) ---
    def build_planner_context(self, goal: str) -> str:
        """Assemble knowledge context string for the planner prompt.
        Calls abstract read methods and formats into a structured string.
        Enforces 2000-char limit to control prompt length.
        """
        ...

    # --- Lifecycle ---
    @abstractmethod
    def close(self) -> None: ...
```

**Design decision**: Semantic and graph operations have default no-op implementations on the base class. A Stage 1 (pure SQLite, no embeddings) implementation would also work. Stage 2 overrides all of them.

---

### 3.2 `src/memory/embeddings.py` — Embedding Manager

Lazy-loaded wrapper around sentence-transformers. Model loads only on first use (~80MB download, ~1-2s load).

**Class: `EmbeddingManager`**

| Method | Input | Output | Description |
|--------|-------|--------|-------------|
| `embed(text)` | str | numpy.ndarray (384,) | Embed single text |
| `embed_batch(texts)` | list[str] | numpy.ndarray (N, 384) | Batch embed |
| `cosine_similarity(a, b)` | two arrays | float | Dot product (normalized) |
| `cosine_similarity_matrix(query, corpus)` | query + matrix | ndarray (N,) | Vectorized similarity |
| `to_bytes(embedding)` | ndarray | bytes | Serialize for SQLite BLOB |
| `from_bytes(blob)` | bytes | ndarray | Deserialize from BLOB |

**Key design**:
- **Lazy loading**: `_model = None` in `__init__`. Loaded on first `embed()` call.
- **Thread-safe**: `threading.Lock()` around model loading.
- **Singleton**: Module-level `get_embedding_manager()` factory — one model per process.
- **Normalized embeddings**: `normalize_embeddings=True` on encode, so cosine similarity = simple dot product.

**Performance**: all-MiniLM-L6-v2 encodes ~2000 sentences/sec on CPU. For 50 candidates, embedding takes <100ms total — negligible vs LLM/API calls.

---

### 3.3 `src/memory/knowledge_store.py` — SQLiteKnowledgeStore

The core implementation: SQLite for structured data + BLOBs for embeddings.

**Constructor**: `SQLiteKnowledgeStore(db_path="knowledge.db", embedding_manager=None)`
- Creates tables on init via `CREATE TABLE IF NOT EXISTS`
- Uses WAL journal mode for concurrent reads
- `check_same_thread=False` for LangGraph's threaded @task execution

**Key methods**:

| Method | What It Does |
|--------|-------------|
| `store_video()` | INSERT OR REPLACE + embed title+desc as BLOB + update channel reputation |
| `store_channel_reputation()` | UPSERT with incremental averaging: `new_avg = (total + new) / (count + 1)` |
| `store_strategy_result()` | Normalize goal → stable key, UPSERT with incremental averaging |
| `get_known_channels(topic)` | SELECT WHERE topic LIKE '%keyword%' AND avg_score >= threshold |
| `get_best_strategy(goal_type)` | Normalize goal, SELECT ORDER BY avg_satisfaction DESC LIMIT 1 |
| `semantic_search_videos(query)` | Embed query, load all embeddings into numpy matrix, matrix-vector dot product, top-N |
| `is_semantically_similar(a, b)` | Embed both, dot product >= threshold |
| `build_planner_context(goal)` | Combines all read operations into a formatted string (max 2000 chars) |

**Goal normalization**: `_normalize_goal("raw India wildlife expedition footage")` → `"expedition footage india raw wildlife"` (lowercase, stopwords removed, sorted). This produces stable keys for strategy lookup.

---

### 3.4 `src/memory/knowledge_graph.py` — NetworkX Graph Manager

Typed directed graph with JSON persistence.

**Constructor**: `KnowledgeGraph(graph_path="knowledge_graph.json")`
- Loads existing JSON on init, or creates empty DiGraph

**Node Types**:

| Type | ID Format | Attributes |
|------|-----------|------------|
| Video | `video:{video_id}` | `title`, `channel_id`, `score`, `node_type="video"` |
| Channel | `channel:{channel_id}` | `name`, `node_type="channel"` |
| Topic | `topic:{normalized}` | `name`, `node_type="topic"` |
| Region | `region:{normalized}` | `name`, `node_type="region"` |

**Edge Types**:

| Edge | From → To | Attributes |
|------|-----------|------------|
| `published_by` | Video → Channel | — |
| `about` | Video → Topic | `confidence` |
| `covers` | Channel → Topic | `video_count`, `avg_score` |
| `located_in` | Channel → Region | — |
| `related_to` | Topic → Topic | `strength` |

**Key methods**:

| Method | Description |
|--------|-------------|
| `add_video(video, score, topics)` | Create Video/Channel/Topic nodes + edges |
| `extract_topics(video, sub_goals)` | Extract from tags + sub_goals + title heuristics (no LLM needed) |
| `get_channels_for_topic(topic)` | Traverse incoming `covers` edges from topic node |
| `get_related_topics(topic)` | Two-hop: topic → videos → other topics |
| `get_channels_connected_to(topic, max_hops)` | BFS from topic, collect all Channel nodes |
| `merge_from_search(videos, scores, sub_goals)` | Batch add all videos from one iteration, save once |
| `_save()` | `nx.node_link_data(G)` → JSON file |
| `_load()` | JSON file → `nx.node_link_graph()` |

**Topic extraction** (zero-cost, no LLM):
1. Video tags filtered to meaningful ones (length > 2, not generic)
2. Sub-goal aspects and descriptions from planner output
3. Capitalized multi-word phrases from title (heuristic NLP)

---

## 4. Modified Files

### 4.1 `src/config.py` — Add Knowledge Settings

```python
# New fields in Settings class:
knowledge_db_path: str = "knowledge.db"
knowledge_graph_path: str = "knowledge_graph.json"
embedding_model: str = "all-MiniLM-L6-v2"
semantic_dedup_threshold: float = 0.85
enable_knowledge_layer: bool = True
enable_embeddings: bool = True
enable_knowledge_graph: bool = True
```

All toggleable. `enable_knowledge_layer=false` = agent works exactly as before.

### 4.2 `src/utils/dedup.py` — Upgrade with Semantic Dedup

**Change**: `deduplicate()` gains an optional `embedding_manager` parameter.

```python
def deduplicate(new_candidates, existing, seen_ids, embedding_manager=None):
    # Step 1: ID dedup (unchanged)
    if candidate.video_id in seen_ids: continue

    # Step 2: Semantic or string dedup
    if embedding_manager:
        # Embed all titles, cosine similarity >= 0.85 = duplicate
        # Batch embed for efficiency
    else:
        # Fall back to existing SequenceMatcher (0.80 threshold)
```

**Backward compatible**: Without `embedding_manager`, behavior is identical to today.

### 4.3 `src/nodes/filter.py` — Use Semantic Dedup

**Change**: Obtain embedding manager and pass to `deduplicate()`.

```python
def filter_candidates(new_candidates, existing, seen_ids, preferences=None):
    settings = get_settings()
    embedding_mgr = get_embedding_manager() if settings.enable_embeddings else None
    unique = deduplicate(new_candidates, existing, seen_ids, embedding_manager=embedding_mgr)
    # ... rest unchanged
```

### 4.4 `src/models/prompts.py` — Enhanced Planner Prompt

**Change**: Add `<knowledge_context>` section and guidance.

```
<knowledge_context>
{knowledge_context}
</knowledge_context>
```

New instruction:
```
5. **Use knowledge context** if provided:
   - Prioritize known-good channels — search for them by name
   - If a best strategy is suggested, follow it unless your analysis disagrees
   - Known high-scoring videos indicate what kind of content works — generate similar queries
   - ALSO explore new angles beyond what's known
```

### 4.5 `src/nodes/planner.py` — Accept Knowledge Context

**Change**: New parameter `knowledge_context: str = ""` passed into prompt formatting.

```python
@task
def plan_queries(goal, preferences, previous_queries, candidates, strategy,
                 knowledge_context=""):  # NEW
    prompt = PLANNER_PROMPT.format(
        ...
        knowledge_context=knowledge_context or "No prior knowledge — explore broadly.",
    )
```

### 4.6 `src/agent.py` — Core Integration

**Three integration points**:

#### Before the loop (knowledge consultation):
```python
# Initialize knowledge layer
knowledge = None
knowledge_context = ""

if settings.enable_knowledge_layer:
    knowledge = SQLiteKnowledgeStore(
        db_path=settings.knowledge_db_path,
        embedding_manager=get_embedding_manager() if settings.enable_embeddings else None,
    )
    if settings.enable_knowledge_graph:
        graph = KnowledgeGraph(graph_path=settings.knowledge_graph_path)

    # Build context + override strategy
    knowledge_context = knowledge.build_planner_context(goal)
    best_strategy = knowledge.get_best_strategy(goal)
    if best_strategy:
        strategy = best_strategy  # Warm start!
```

#### During the loop (pass context to planner):
```python
plan = plan_queries(
    ...,
    knowledge_context=knowledge_context,  # NEW
).result()
```

#### After the loop (persist knowledge):
```python
if knowledge and evaluation:
    try:
        score_map = {s.video_id: s for s in evaluation.scores}
        for candidate in all_candidates:
            if candidate.video_id in score_map:
                knowledge.store_video(candidate, score_map[candidate.video_id], strategy, goal)
        knowledge.store_strategy_result(goal, strategy, evaluation.satisfaction)
        if graph:
            graph.merge_from_search(all_candidates, score_map, plan.sub_goals)
    except Exception as e:
        log.warning("agent.knowledge_store_failed", error=str(e))
```

**Critical**: Knowledge layer is wrapped in try/except. Failures are logged but never prevent the agent from returning results. Strictly additive.

### 4.7 `requirements.txt` — Add Dependencies

```
sentence-transformers>=3.0
networkx>=3.0
numpy>=1.24
```

### 4.8 `.gitignore` — Add Runtime Data Files

```
knowledge.db
knowledge_graph.json
```

---

## 5. SQLite Schema

### 5 Tables

```sql
-- Table 1: Every video the agent has ever seen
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
    tags             TEXT DEFAULT '[]',         -- JSON array
    score_overall    REAL,
    score_relevance  INTEGER,
    score_freshness  INTEGER,
    score_production INTEGER,
    score_uniqueness INTEGER,
    score_authority  INTEGER,
    found_via_strategy TEXT,
    goal_type        TEXT,
    embedding        BLOB,                     -- 384-dim float32 = 1,536 bytes
    found_at         TEXT DEFAULT (datetime('now'))
);

-- Table 2: Channel reputation per topic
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

-- Table 3: Strategy effectiveness per goal type
CREATE TABLE IF NOT EXISTS strategies (
    goal_keywords      TEXT NOT NULL,
    strategy           TEXT NOT NULL,
    avg_satisfaction   REAL DEFAULT 0.0,
    total_satisfaction REAL DEFAULT 0.0,
    times_used         INTEGER DEFAULT 0,
    last_used_at       TEXT DEFAULT (datetime('now')),
    PRIMARY KEY (goal_keywords, strategy)
);

-- Table 4: Contextual user preferences
CREATE TABLE IF NOT EXISTS preferences (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    preference TEXT NOT NULL,
    context    TEXT NOT NULL,
    reason     TEXT DEFAULT '',
    embedding  BLOB,
    created_at TEXT DEFAULT (datetime('now'))
);

-- Table 5: Search session audit trail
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
```

### Storage Estimates

| 10,000 videos | Embeddings | Metadata | Total |
|----------------|-----------|----------|-------|
| videos table | 15 MB | 5 MB | ~20 MB |
| channels table | 1 MB | 0.5 MB | ~1.5 MB |
| **Total** | | | **~22 MB** |

---

## 6. NetworkX Graph Design

### Visual Structure

```
                    ┌──────────┐
                    │ Region:  │
                    │ India    │
                    └────▲─────┘
                         │ located_in
                    ┌────┴──────────┐
                    │ Channel:      │
                    │ WildIndia     │
                    │ Vlogs         │
                    └─▲──────────┬──┘
           published_by│         │covers
                    ┌──┴───┐  ┌──▼──────┐
                    │Video:│  │ Topic:  │
                    │Tiger │  │ wildlife│
                    │Safari│  └──▲──────┘
                    └──┬───┘     │about
                       │about    │
                    ┌──▼───┐  ┌──┴──────┐
                    │Topic:│──│ Topic:  │
                    │tigers│  │ safari  │
                    └──────┘  └─────────┘
                     related_to
```

### Growth Projections

| After N searches | Nodes | Edges | JSON size |
|-----------------|-------|-------|-----------|
| 1 search | ~30 | ~60 | ~15 KB |
| 10 searches | ~200 | ~500 | ~100 KB |
| 50 searches | ~800 | ~2000 | ~400 KB |
| 100 searches | ~1500 | ~4000 | ~800 KB |

NetworkX handles up to ~100K nodes with negligible latency. No concern here.

---

## 7. Embedding Pipeline

### Architecture

```
                    ┌────────────────────────────┐
                    │    EmbeddingManager         │
                    │    (Singleton, Lazy-Load)    │
                    │                              │
                    │    Model: all-MiniLM-L6-v2   │
                    │    Dim: 384, CPU-only         │
                    │    ~80MB download (once)      │
                    │    ~1-2s load time             │
                    └──────────┬─────────────────┘
                               │
          ┌────────────────────┼──────────────────────┐
          │                    │                      │
  ┌───────▼────────┐  ┌───────▼────────┐  ┌──────────▼──────┐
  │  DEDUP          │  │  STORE          │  │  SEARCH          │
  │                 │  │                 │  │                  │
  │  embed(title)   │  │  embed(title+   │  │  embed(query)    │
  │  dot(a, b)      │  │  desc[:200])    │  │  load all BLOBs  │
  │  >= 0.85?       │  │  store as BLOB  │  │  matrix @ query  │
  │                 │  │  in SQLite      │  │  top-N results   │
  └─────────────────┘  └────────────────┘  └──────────────────┘
```

### Lifecycle of an Embedding

1. Video arrives from YouTube API with `title` and `description`
2. During `knowledge.store_video()`: `embed(title + " " + description[:200])` → 384-dim float32
3. Serialized via `.tobytes()` (1,536 bytes) → stored in SQLite `embedding` BLOB column
4. During `semantic_search_videos(query)`:
   - Embed query string
   - Load all non-NULL embeddings from SQLite into numpy matrix
   - Single matrix-vector dot product (`corpus @ query`) → all similarity scores
   - Return top-N

### Why Normalized Embeddings

`normalize_embeddings=True` during encoding means all vectors are unit-length. This means:
- Cosine similarity = dot product (no division needed)
- `corpus_matrix @ query_vector` directly produces cosine similarities
- Faster, simpler, numerically stable

---

## 8. Agent Integration Data Flow

### Complete Flow Diagram

```
Agent Start
    │
    ├── initialize SQLiteKnowledgeStore(knowledge.db)
    ├── initialize KnowledgeGraph(knowledge_graph.json)
    │
    ▼
┌─────────────────────────────────────────────────────────┐
│  KNOWLEDGE CONSULTATION (before loop)                    │
│                                                          │
│  knowledge.build_planner_context(goal) produces:         │
│  ┌────────────────────────────────────────────────────┐  │
│  │ Known channels:                                     │  │
│  │   WildIndia Vlogs (wildlife, avg 8.5, seen 3x)     │  │
│  │   Roaming Jungles (wildlife, avg 7.2, seen 2x)     │  │
│  │                                                     │  │
│  │ Best strategy: "channel" (satisfaction 8.2/10)      │  │
│  │                                                     │  │
│  │ Known high-scoring videos:                          │  │
│  │   "Tiger Safari Ranthambore" (9.1/10)               │  │
│  │   "Walking with Tigers" (8.7/10)                    │  │
│  │                                                     │  │
│  │ User preferences:                                   │  │
│  │   Prefers amateur footage (wildlife context)        │  │
│  │   Dislikes mainstream documentaries                 │  │
│  │                                                     │  │
│  │ Related topics (graph):                             │  │
│  │   wildlife → tigers, safari, national parks, India  │  │
│  │   Channels: WildIndia Vlogs, KABIR UK18             │  │
│  └────────────────────────────────────────────────────┘  │
│                                                          │
│  strategy = "channel" (overridden from knowledge)        │
└────────────────────────┬────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│  ITERATION LOOP (existing, with knowledge enhancements)  │
│                                                          │
│  1. PLAN (receives knowledge_context in prompt)          │
│     → Planner generates queries informed by past data    │
│                                                          │
│  2. SEARCH (unchanged)                                   │
│     → Parallel fan-out YouTube API calls                 │
│                                                          │
│  3. FILTER (upgraded dedup)                              │
│     → Embedding cosine similarity >= 0.85 for dedup     │
│     → Falls back to SequenceMatcher if no embeddings     │
│                                                          │
│  4. EVALUATE (unchanged)                                 │
│     → 5-axis rubric scoring                              │
│                                                          │
│  5. REFLECT (unchanged)                                  │
│     → Strategy switching                                 │
└────────────────────────┬────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────┐
│  KNOWLEDGE PERSISTENCE (after loop)                      │
│                                                          │
│  For each scored candidate:                              │
│    knowledge.store_video(video, score, strategy, goal)   │
│      → Embed title+desc → BLOB in SQLite                 │
│      → Update channel reputation (incremental avg)       │
│                                                          │
│  knowledge.store_strategy_result(goal, strategy, sat.)   │
│    → Normalize goal → stable key                         │
│    → UPSERT with incremental satisfaction average        │
│                                                          │
│  graph.merge_from_search(videos, scores, sub_goals)      │
│    → Create Video/Channel/Topic nodes                    │
│    → Create published_by/about/covers edges              │
│    → Save graph to JSON                                  │
│                                                          │
│  knowledge.store_session(session_id, goal, stats)        │
│    → Audit trail for analytics                           │
└─────────────────────────────────────────────────────────┘
```

---

## 9. Implementation Order

### Dependency Graph

```
                    config.py (settings)
                    /        \
                   /          \
        base_store.py    embeddings.py
              |               |
              |          knowledge_graph.py
              |         /
        knowledge_store.py
              |
        ┌─────┼──────────┐
        |     |           |
    dedup.py  filter.py   prompts.py
        |     |           |
        └─────┼───────────┘
              |
         planner.py
              |
          agent.py
              |
    requirements.txt + .gitignore + .env.example
```

### Step-by-Step Order

| Step | File | Dependencies | Can Parallelize? |
|------|------|-------------|-----------------|
| 1 | `src/config.py` (add settings) | None | Yes |
| 2 | `src/memory/base_store.py` (interface) | Existing schemas | Yes |
| 3 | `src/memory/embeddings.py` (embedding mgr) | Config | Yes |
| 4 | `src/memory/knowledge_graph.py` (NetworkX) | Existing schemas | Yes |
| 5 | `src/memory/knowledge_store.py` (SQLite impl) | Steps 2, 3, 4 | After 2-4 |
| 6 | `src/utils/dedup.py` (upgrade) | Step 3 | After 3 |
| 7 | `src/models/prompts.py` (enhanced prompt) | None | Yes |
| 8 | `src/nodes/planner.py` (accept context) | Step 7 | After 7 |
| 9 | `src/nodes/filter.py` (semantic dedup) | Step 6 | After 6 |
| 10 | `src/agent.py` (integration) | Steps 5, 8, 9 | Last |
| 11 | `requirements.txt`, `.gitignore`, `.env.example` | None | Anytime |

**Steps 1-4 can be built in parallel. Steps 6-9 can be built in parallel after step 5. Step 10 is last.**

---

## 10. Testing Strategy

### Unit Tests

| Test File | What It Tests |
|-----------|---------------|
| `tests/test_embeddings.py` | Lazy loading, embed/batch, cosine similarity, to_bytes/from_bytes round-trip, singleton |
| `tests/test_knowledge_store.py` | All 5 tables CRUD, incremental averaging, semantic search, goal normalization, build_planner_context |
| `tests/test_knowledge_graph.py` | Node/edge creation, traversal queries, JSON persistence round-trip, merge_from_search, extract_topics |
| `tests/test_dedup.py` | SequenceMatcher fallback, embedding-based catches semantic duplicates, ID dedup priority |

### Integration Tests

| Test | What It Verifies |
|------|-----------------|
| Full agent run (mocked YouTube) | knowledge.db created and populated, knowledge_graph.json created |
| Second agent run | Planner receives non-empty knowledge_context, strategy overridden |
| `enable_knowledge_layer=false` | Identical behavior to pre-Stage-2 agent |

### Key Test Cases

```python
# Semantic dedup catches what SequenceMatcher misses
assert is_semantically_similar("Tiger Safari Ranthambore", "Ranthambore Big Cat Experience")  # True
assert not is_semantically_similar("Tiger Safari", "Python Programming")  # False

# Strategy learning
store.store_strategy_result("wildlife", "keyword", satisfaction=5)
store.store_strategy_result("wildlife", "channel", satisfaction=8)
store.store_strategy_result("wildlife", "filter", satisfaction=6)
assert store.get_best_strategy("wildlife") == "channel"

# Channel reputation
store.store_channel_reputation("ch1", "WildIndia", "wildlife", 8.0)
store.store_channel_reputation("ch1", "WildIndia", "wildlife", 9.0)
channels = store.get_known_channels("wildlife")
assert channels[0]["avg_score"] == 8.5  # incremental average

# Graph traversal
graph.add_video(video, score=8.5, topics=["wildlife", "tigers"])
channels = graph.get_channels_for_topic("wildlife")
related = graph.get_related_topics("tigers")
assert "wildlife" in related
```

---

## 11. Cognee Migration Path (Stage 3)

### The Swap

```python
# src/agent.py — the ONLY change needed:

if settings.knowledge_backend == "cognee":
    from src.memory.cognee_store import CogneeKnowledgeStore
    knowledge = CogneeKnowledgeStore(...)
else:
    knowledge = SQLiteKnowledgeStore(...)

# Everything else stays identical — same interface, same agent code
```

### Method Mapping

| BaseKnowledgeStore | SQLiteKnowledgeStore (Stage 2) | CogneeKnowledgeStore (Stage 3) |
|-------------------|-------------------------------|-------------------------------|
| `store_video()` | INSERT into SQLite + embed | `cognee.add()` + `cognee.cognify()` |
| `semantic_search_videos()` | Matrix dot product over BLOBs | `cognee.search(query)` |
| `get_channels_for_topic()` | NetworkX graph traversal | `cognee.search()` with graph type |
| `build_planner_context()` | Inherited — calls methods above | Inherited — calls methods above |

### Data Migration Script

```python
# One-time migration: SQLite → Cognee
store = SQLiteKnowledgeStore("knowledge.db")
for video in store.get_all_videos():
    await cognee.add(video.to_dict())
await cognee.cognify()
```

---

## 12. Risk Analysis

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| First-run model download (80MB) | Certain | UX delay on first use | Document in README, lazy load |
| SQLite thread contention | Low | Write failures | WAL mode, writes only after loop |
| Embedding model quality | Low | Poor dedup/search | all-MiniLM-L6-v2 is well-proven |
| Knowledge context too large | Medium | Prompt overflow | 2000-char limit in build_planner_context |
| Graph JSON corruption | Very low | Lost graph data | Try/except on load, rebuild from SQLite |
| sentence-transformers import failure | Low | No embeddings | Graceful fallback to SequenceMatcher |
| Groq rate limit with longer prompts | Medium | Plan call fails | Knowledge context is <2000 chars = ~500 tokens |

### Failsafe Design

Every knowledge layer operation is:
1. **Wrapped in try/except** — failures logged, never crash the agent
2. **Togglable** — `enable_knowledge_layer=false` = pre-Stage-2 behavior
3. **Additive** — no existing code paths are modified, only extended
4. **Degradable** — if embeddings fail, dedup falls back to SequenceMatcher; if graph fails, knowledge_context is shorter but still works from SQLite

---

## Summary

### New Files (4)
- `src/memory/base_store.py` — Abstract interface (future-proof for Cognee)
- `src/memory/embeddings.py` — Lazy-loaded sentence-transformers wrapper
- `src/memory/knowledge_graph.py` — NetworkX typed graph with JSON persistence
- `src/memory/knowledge_store.py` — SQLite implementation with semantic search

### Modified Files (7)
- `src/config.py` — Knowledge layer settings
- `src/utils/dedup.py` — Embedding-based semantic dedup
- `src/nodes/filter.py` — Pass embedding manager to dedup
- `src/models/prompts.py` — Knowledge context section in planner prompt
- `src/nodes/planner.py` — Accept knowledge_context parameter
- `src/agent.py` — Consult knowledge before loop, persist after loop
- `requirements.txt` — sentence-transformers, networkx, numpy

### Dependencies Added
- `sentence-transformers>=3.0` (~80MB model download on first use)
- `networkx>=3.0` (lightweight, pure Python)
- `numpy>=1.24` (transitive, already present)

### Total Estimated Code
- New: ~600 lines
- Modified: ~80 lines
- Tests: ~300 lines