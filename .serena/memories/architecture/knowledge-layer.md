# Knowledge Layer (Stage 2 — Implemented)

## Components
1. **SQLiteKnowledgeStore** (src/memory/knowledge_store.py) — 6 tables, embedding BLOBs
2. **EmbeddingManager** (src/memory/embeddings.py) — lazy-loaded all-MiniLM-L6-v2, singleton, cached
3. **KnowledgeGraph** (src/memory/knowledge_graph.py) — NetworkX DiGraph, JSON persistence
4. **BaseKnowledgeStore** (src/memory/base_store.py) — Abstract interface for Cognee migration

## SQLite Schema (knowledge.db)
- `videos` — every video ever seen, with scores + 384-dim embedding BLOB
- `channels` — channel reputation per topic (incremental avg scoring)
- `strategies` — which strategy works for which goal type
- `preferences` — contextual user preferences with embeddings
- `negative_signals` — channels to avoid per topic (times_seen >= 2 to trigger)
- `search_sessions` — audit trail of every search run

## Knowledge Graph (knowledge_graph.json)
- Node types: Video, Channel, Topic, Region (prefixed IDs: `video:`, `channel:`, `topic:`, `region:`)
- Edge types: published_by, about, covers (with video_count + avg_score), located_in, related_to
- Topic extraction: from video tags (filtered through JUNK_TAGS stoplist) + planner sub_goals
- Queries: get_channels_for_topic(), get_related_topics() (two-hop), get_channels_connected_to()

## How It Integrates with Agent
- **Before loop**: `knowledge.build_planner_context(goal)` → injected into `<knowledge_context>` in planner prompt
- **Strategy override**: `knowledge.get_best_strategy(goal)` → overrides default "keyword"
- **During loop**: `embedding_manager` passed to `filter_candidates()` for semantic dedup
- **After loop**: stores all scored videos, channel reputation, strategy results, negative signals, session metadata, and merges into graph
- **Preference extraction**: if 2+ videos scored uniqueness >= 8, stores "Prefers niche content"

## Configuration (.env)
```
ENABLE_KNOWLEDGE_LAYER=true   # Master toggle
ENABLE_EMBEDDINGS=true        # Semantic dedup + search
ENABLE_KNOWLEDGE_GRAPH=true   # NetworkX graph
KNOWLEDGE_DB_PATH=knowledge.db
KNOWLEDGE_GRAPH_PATH=knowledge_graph.json
EMBEDDING_MODEL=all-MiniLM-L6-v2
```

## Warm Start Flow
Search #1 (cold) → stores knowledge → Search #2 (warm: known channels, best strategy, preferences in prompt)
- After 1 search: 57 videos, 56 channels, 284 topics, 397 graph nodes stored
- Planner receives known-good channels by name, uses learned strategy
