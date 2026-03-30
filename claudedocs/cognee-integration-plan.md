# Cognee Integration Plan — Replace Custom Knowledge Layer with Cognee

**Date**: 2026-03-30
**Branch**: `feat/cognee-integration`
**Status**: Detailed Plan

---

## Executive Summary

Replace our custom 750-line knowledge layer (SQLite + sentence-transformers + NetworkX) with **Cognee** — an open-source AI memory engine. Cognee is free, runs with Groq via LiteLLM internally, and gives us auto-ontology mapping, self-improving knowledge graph, and semantic search out of the box.

**Key discovery**: Cognee uses **LiteLLM** under the hood. LiteLLM supports Groq natively via `groq/` model prefix. This means Cognee + Groq = **fully free**.

---

## Why This Makes Sense Now

### What We Built (750 lines of custom code)

| Component | Lines | What It Does |
|-----------|-------|-------------|
| `base_store.py` | 130 | Abstract interface |
| `knowledge_store.py` | 310 | SQLite 6 tables + semantic search |
| `embeddings.py` | 115 | sentence-transformers wrapper |
| `knowledge_graph.py` | 240 | NetworkX DiGraph + JSON persistence |
| **Total** | **~750** | Manual knowledge management |

### What Cognee Replaces It With

| Our Custom Code | Cognee Equivalent |
|---|---|
| SQLite 6 tables | Cognee's built-in SQLite + vector DB (LanceDB) |
| sentence-transformers embeddings | Cognee's embedding pipeline (configurable provider) |
| NetworkX knowledge graph | Cognee's graph DB (Kuzu by default, or Neo4j/FalkorDB) |
| Manual topic extraction from tags | **Auto-ontology** — LLM extracts entities + relationships |
| Manual channel reputation tracking | **Auto-relationship** — Cognee discovers connections |
| `build_planner_context()` | `cognee.search()` with semantic + graph hybrid retrieval |
| 750 lines of custom code | `pip install cognee` + ~50 lines of integration |

### What Cognee Adds That We Can't Easily Build

1. **Auto-ontology mapping**: Feed it "Tiger Safari in Ranthambore by WildIndia Vlogs" and it automatically extracts: Entity(Tiger), Entity(Ranthambore), Entity(WildIndia Vlogs), Relation(Tiger, located_in, Ranthambore), Relation(WildIndia Vlogs, covers, Tiger)
2. **Self-improving graph**: Every `cognify()` call refines the knowledge structure
3. **Hybrid retrieval**: Combines vector similarity + graph traversal in one search
4. **Graph visualization**: `cognee.visualize_graph()` → interactive HTML
5. **92.5% accuracy** vs traditional RAG's 60% (their benchmark)

---

## How Cognee + Groq Works (Zero Cost)

### The Key Insight: LiteLLM

Cognee routes ALL LLM requests through **LiteLLM**. LiteLLM supports Groq natively via the `groq/` model prefix:

```python
# LiteLLM internally does:
from litellm import completion
response = completion(
    model="groq/llama-3.3-70b-versatile",  # Groq prefix
    messages=[...]
)
```

This means we configure Cognee with `LLM_PROVIDER="custom"` and `LLM_MODEL="groq/llama-3.3-70b-versatile"`, and it uses our free Groq API key.

### Configuration (.env)

```env
# Cognee LLM — uses Groq via LiteLLM (FREE)
LLM_PROVIDER=custom
LLM_MODEL=groq/llama-3.3-70b-versatile
LLM_API_KEY=gsk_...                          # Same Groq key we already have
LLM_ENDPOINT=https://api.groq.com/openai/v1

# Cognee Embeddings — local via Ollama or use Groq
EMBEDDING_PROVIDER=custom
EMBEDDING_MODEL=groq/llama-3.3-70b-versatile  # Groq supports embeddings too
EMBEDDING_API_KEY=gsk_...

# OR use local embeddings (keeps our sentence-transformers approach):
# EMBEDDING_PROVIDER=ollama
# EMBEDDING_MODEL=nomic-embed-text
# EMBEDDING_ENDPOINT=http://localhost:11434/api/embeddings

# Cognee Storage (all local, no external services)
DB_PROVIDER=sqlite
VECTOR_DB_PROVIDER=lancedb
GRAPH_DATABASE_PROVIDER=kuzu

# Structured output framework
STRUCTURED_OUTPUT_FRAMEWORK=BAML
```

### Cost: $0

| Component | Provider | Cost |
|-----------|----------|------|
| LLM (cognify + search) | Groq free tier | $0 |
| Embeddings | Groq or local sentence-transformers | $0 |
| Vector DB | LanceDB (local file) | $0 |
| Graph DB | Kuzu (local file) | $0 |
| SQLite | Local file | $0 |

---

## Architecture: Before vs After

### Before (Current — Custom Knowledge Layer)

```
Agent Loop
  │
  ├── BEFORE: SQLiteKnowledgeStore.build_planner_context()
  │            ├── SQLite queries (channels, strategies, videos)
  │            ├── NetworkX graph traversal (topics, relations)
  │            └── sentence-transformers semantic search
  │
  ├── DURING: EmbeddingManager for semantic dedup in filter
  │
  └── AFTER:  SQLiteKnowledgeStore.store_video()
              SQLiteKnowledgeStore.store_strategy_result()
              KnowledgeGraph.merge_from_search()
```

### After (Cognee Integration)

```
Agent Loop
  │
  ├── BEFORE: cognee.search(goal) → hybrid retrieval
  │            ├── Vector similarity (finds relevant past videos)
  │            ├── Graph traversal (finds related channels/topics)
  │            └── Returns structured knowledge context
  │
  ├── DURING: cognee search for semantic dedup (optional)
  │
  └── AFTER:  cognee.add(video_data, dataset_name=session_id)
              cognee.cognify([session_id])
              └── Auto-extracts entities, relationships, embeddings
              └── Builds/updates knowledge graph automatically
```

---

## Two Integration Approaches

### Approach A: Direct Cognee API (Recommended)

Use `cognee.add()`, `cognee.cognify()`, `cognee.search()` directly in our agent.

```python
import cognee

# After search: store all found videos
for video in scored_videos:
    video_text = f"""
    Video: {video.title}
    Channel: {video.channel_name}
    Score: {video.score.overall}/10
    Topics: {', '.join(video.tags[:5])}
    Description: {video.description[:200]}
    Strategy: {strategy}
    Goal: {goal}
    """
    await cognee.add(video_text, dataset_name=f"search_{session_id}")

# Build knowledge graph from this search
await cognee.cognify([f"search_{session_id}"])

# Before next search: query accumulated knowledge
results = await cognee.search("channels good for wildlife footage in India")
# Returns: entities, relationships, and relevant past data
```

**Pros**: Full control, can shape what we store, simpler
**Cons**: Must handle async, more custom code

### Approach B: LangGraph Integration Package

Use `cognee-integration-langgraph` with sessionized tools.

```python
from cognee_integration_langgraph import get_sessionized_cognee_tools

add_tool, search_tool = get_sessionized_cognee_tools(session_id=user_id)

# Store knowledge
await add_tool.ainvoke({"input": video_summary_text})

# Retrieve knowledge
prior_knowledge = await search_tool.ainvoke({
    "input": "What channels produce good wildlife content in India?"
})
```

**Pros**: Cleaner integration, session isolation built-in
**Cons**: Less control over what's stored, async-only, extra dependency

### Recommendation: Approach A (Direct API)

More control over data format and query construction. We know exactly what we want to store (video metadata + scores) and query (channels, strategies, preferences).

---

## Implementation Plan

### What Gets Replaced

| Current File | Action | Reason |
|---|---|---|
| `src/memory/knowledge_store.py` | **Replace** with CogneeKnowledgeStore | Cognee handles storage |
| `src/memory/knowledge_graph.py` | **Remove** | Cognee builds graph automatically |
| `src/memory/embeddings.py` | **Keep as fallback** for semantic dedup | Cognee handles storage embeddings, but we may want local dedup |
| `src/memory/base_store.py` | **Keep** | Abstract interface still valuable |
| `src/memory/user_profile.py` | **Remove** | Was already unused |

### What Gets Added

| New File | Purpose | Lines (est.) |
|---|---|---|
| `src/memory/cognee_store.py` | CogneeKnowledgeStore implementing BaseKnowledgeStore | ~250 |
| `src/memory/cognee_config.py` | Cognee-specific configuration and initialization | ~50 |

### What Gets Modified

| File | Change |
|---|---|
| `src/agent.py` | Swap SQLiteKnowledgeStore for CogneeKnowledgeStore, add async wrapper |
| `src/config.py` | Add `knowledge_backend` setting ("sqlite" or "cognee") |
| `src/nodes/filter.py` | Keep embedding dedup (local) OR use cognee search for dedup |
| `requirements.txt` | Add `cognee` |
| `.env.example` | Add Cognee config vars |

### What Stays Unchanged

- All 6 agent nodes (planner, searcher, filter, evaluator, reflector, composer)
- All Pydantic schemas
- All prompt templates
- YouTube API tools
- main.py CLI
- The entire agent loop logic

---

## Detailed File Plan

### New: `src/memory/cognee_store.py`

```python
"""Cognee-backed knowledge store implementing BaseKnowledgeStore.

Uses cognee.add() + cognee.cognify() for knowledge ingestion,
and cognee.search() for hybrid retrieval (vector + graph).
"""
import asyncio
import cognee
from src.memory.base_store import BaseKnowledgeStore

class CogneeKnowledgeStore(BaseKnowledgeStore):

    def __init__(self, session_id: str = "default"):
        self.session_id = session_id
        self._initialized = False

    async def _ensure_init(self):
        if not self._initialized:
            await cognee.prune.prune_system(metadata=True)  # first run only
            self._initialized = True

    # --- Write operations ---

    def store_video(self, video, score, strategy, goal_type):
        """Store video as text for cognee to extract entities from."""
        text = self._format_video_for_cognee(video, score, strategy, goal_type)
        asyncio.run(self._async_store(text))

    async def _async_store(self, text):
        await self._ensure_init()
        await cognee.add(text, dataset_name=f"session_{self.session_id}")

    def store_channel_reputation(self, channel_id, name, topic, score):
        text = f"Channel '{name}' (ID: {channel_id}) covers '{topic}' with quality score {score}/10."
        asyncio.run(self._async_store(text))

    def store_strategy_result(self, goal_keywords, strategy, satisfaction):
        text = f"Search strategy '{strategy}' for goal '{goal_keywords}' achieved satisfaction {satisfaction}/10."
        asyncio.run(self._async_store(text))

    def store_preference(self, preference, context, reason=""):
        text = f"User preference: {preference}. Context: {context}. Reason: {reason}"
        asyncio.run(self._async_store(text))

    def store_negative_signal(self, channel_id, topic, reason=""):
        text = f"Negative signal: channel {channel_id} is poor for '{topic}'. Reason: {reason}"
        asyncio.run(self._async_store(text))

    # --- Cognify (build/update knowledge graph) ---

    def cognify(self):
        """Trigger knowledge graph construction from all added data."""
        asyncio.run(cognee.cognify([f"session_{self.session_id}"]))

    # --- Read operations (via cognee.search) ---

    def get_known_channels(self, topic, min_score=6.0, limit=10):
        query = f"What channels produce good content about '{topic}'? List with quality scores."
        results = asyncio.run(cognee.search(query))
        return self._parse_channel_results(results, limit)

    def get_best_strategy(self, goal_type):
        query = f"What search strategy works best for goals related to '{goal_type}'?"
        results = asyncio.run(cognee.search(query))
        return self._parse_strategy_result(results)

    def get_user_preferences(self, context):
        query = f"What are the user's content preferences for '{context}'?"
        results = asyncio.run(cognee.search(query))
        return self._parse_preferences(results)

    def get_known_videos(self, topic, min_score=6.0, limit=20):
        query = f"What high-scoring videos have been found about '{topic}'?"
        results = asyncio.run(cognee.search(query))
        return self._parse_video_results(results, limit)

    # --- Semantic operations (native in cognee) ---

    def semantic_search_videos(self, query, limit=10):
        results = asyncio.run(cognee.search(query))
        return self._parse_video_results(results, limit)

    # --- Graph operations (native in cognee) ---

    def get_channels_for_topic(self, topic):
        query = f"What channels are connected to the topic '{topic}'?"
        results = asyncio.run(cognee.search(query))
        return self._parse_channel_names(results)

    def get_related_topics(self, topic):
        query = f"What topics are related to '{topic}'?"
        results = asyncio.run(cognee.search(query))
        return self._parse_topic_names(results)

    # --- Helpers ---

    def _format_video_for_cognee(self, video, score, strategy, goal_type):
        return f"""
Video Title: {video.title}
Video ID: {video.video_id}
Channel: {video.channel_name} (ID: {video.channel_id})
Views: {video.view_count}
Likes: {video.like_count}
Published: {video.published_at}
Duration: {video.duration_seconds} seconds
Tags: {', '.join(video.tags[:10])}
Description: {video.description[:300]}
Score: {score.overall}/10 (relevance={score.relevance}, uniqueness={score.uniqueness}, freshness={score.freshness}, authority={score.authority}, production={score.production})
Found via strategy: {strategy}
Search goal: {goal_type}
"""

    def build_planner_context(self, goal, max_chars=2000):
        """Query cognee for all relevant knowledge about the goal."""
        query = f"""
        For a YouTube search about '{goal}', provide:
        1. Known good channels with scores
        2. Best search strategy from history
        3. Previously found high-scoring videos
        4. User content preferences
        5. Related topics and connections
        """
        results = asyncio.run(cognee.search(query))
        context = self._format_search_results(results)
        return context[:max_chars]

    def close(self):
        pass  # cognee manages its own connections
```

### Modified: `src/config.py`

```python
# Add:
knowledge_backend: str = "cognee"  # "sqlite" or "cognee"
cognee_session_id: str = "default"
```

### Modified: `src/agent.py`

```python
# Replace knowledge initialization:
if settings.enable_knowledge_layer:
    if settings.knowledge_backend == "cognee":
        from src.memory.cognee_store import CogneeKnowledgeStore
        knowledge = CogneeKnowledgeStore(session_id=settings.cognee_session_id)
    else:
        from src.memory.knowledge_store import SQLiteKnowledgeStore
        knowledge = SQLiteKnowledgeStore(...)

# After the loop, add cognify() call:
if knowledge and hasattr(knowledge, 'cognify'):
    knowledge.cognify()  # Build/update knowledge graph
```

---

## Async Handling

Cognee's API is async-only (`await cognee.add()`, `await cognee.cognify()`, `await cognee.search()`). Our agent uses sync LangGraph.

**Solution**: `asyncio.run()` wrapper in CogneeKnowledgeStore methods.

```python
def store_video(self, video, score, strategy, goal_type):
    text = self._format_video_for_cognee(...)
    asyncio.run(self._async_store(text))
```

This is simple and works for our single-threaded CLI. If we later move to async LangGraph (`@entrypoint` supports async), we remove the wrappers.

---

## Data Flow: How Cognee Processes a Search

### After a Search (Store + Cognify)

```
Agent finds 15 scored videos
  │
  ▼
cognee.add() for each video:
  "Video: Tiger Footage, Channel: Abhinandan Sharma, Score: 8.2/10, ..."
  │
  ▼
cognee.cognify() — LLM extracts entities + relationships:
  │
  ├── Entity: "Abhinandan Sharma" (type: Channel)
  ├── Entity: "Tiger" (type: Animal)
  ├── Entity: "Ranthambore" (type: Location)
  ├── Entity: "8.2/10" (type: Score)
  │
  ├── Relation: Abhinandan Sharma → COVERS → Tiger
  ├── Relation: Tiger → FOUND_IN → Ranthambore
  ├── Relation: Abhinandan Sharma → SCORED → 8.2/10
  │
  └── Embeddings generated for each text chunk
      → Stored in LanceDB vector store
```

### Before Next Search (Search)

```
cognee.search("channels good for wildlife in India")
  │
  ├── Vector search: finds similar text chunks from past searches
  ├── Graph traversal: wildlife → tiger → Ranthambore → Abhinandan Sharma
  │
  └── Returns: "Abhinandan Sharma covers tiger content (8.2/10),
                Saurabh Rajput covers wildlife encounters (8.1/10), ..."
```

**This is what we built manually with 750 lines of code — Cognee does it automatically.**

---

## What We Gain vs What We Lose

### We Gain

| Feature | Custom (750 lines) | Cognee |
|---|---|---|
| Ontology mapping | Manual tag extraction | **Automatic** — LLM extracts entities |
| Relationship discovery | Manual edge creation | **Automatic** — LLM discovers relations |
| Knowledge quality | Static, what we code | **Self-improving** with each cognify() |
| Graph visualization | None | `cognee.visualize_graph()` → HTML |
| Hybrid retrieval | Manual vector + SQL | **Native** vector + graph combined |
| Code to maintain | 750 lines | ~250 lines (CogneeKnowledgeStore wrapper) |

### We Lose (Temporarily)

| Feature | Impact | Mitigation |
|---|---|---|
| Deterministic queries | Cognee search returns natural language, not structured dicts | Parse results or accept natural language context |
| Precise channel reputation tracking | Cognee stores text, not incremental avg scores | Include scores in stored text, cognee extracts them |
| Instant knowledge lookup | cognee.search() takes 1-2 seconds (LLM call) | Still faster than YouTube API call |
| Offline dedup | Need LLM for cognee.search() | Keep local sentence-transformers for dedup (hybrid) |

### We Keep Both (Hybrid Approach)

The `BaseKnowledgeStore` interface lets us keep BOTH:

```python
KNOWLEDGE_BACKEND=cognee    # Full Cognee for knowledge management
ENABLE_EMBEDDINGS=true      # Keep local sentence-transformers for fast dedup
```

- **Cognee** handles: knowledge storage, graph building, semantic retrieval
- **Local embeddings** handle: fast dedup during search (no LLM call needed)

---

## Implementation Order

```
Step 1: Install cognee and configure for Groq
  └── pip install cognee
  └── .env: LLM_PROVIDER=custom, LLM_MODEL=groq/llama-3.3-70b-versatile
  └── Test: cognee.add() + cognee.cognify() + cognee.search() work

Step 2: Create CogneeKnowledgeStore
  └── src/memory/cognee_store.py
  └── Implements BaseKnowledgeStore interface
  └── Async wrappers for sync agent

Step 3: Add backend switch to config
  └── KNOWLEDGE_BACKEND=cognee in .env
  └── Agent creates CogneeKnowledgeStore or SQLiteKnowledgeStore based on config

Step 4: Integrate into agent.py
  └── Swap knowledge store initialization
  └── Add cognify() call after loop
  └── Test warm start with cognee.search()

Step 5: Test end-to-end
  └── Run search #1 → verify cognee stores data
  └── Run search #2 → verify cognee provides warm start
  └── Compare quality vs SQLite knowledge layer

Step 6: Update Serena memories + push
```

---

## Dependencies

```
# New
cognee                    # Core cognee package

# Already installed (keep)
sentence-transformers     # Local dedup (hybrid)
networkx                  # Transitive dep of cognee
numpy                     # Transitive dep
```

---

## Risk Analysis

| Risk | Likelihood | Mitigation |
|---|---|---|
| Groq not supported by Cognee directly | Medium | Use `LLM_PROVIDER=custom` with LiteLLM `groq/` prefix |
| cognify() slow on Groq free tier | Medium | Batch cognify once after loop, not per video |
| Groq rate limits during cognify | Medium | cognify() is one operation, not per-video LLM calls |
| cognee.search() returns unstructured text | High | Parse or use as-is in planner prompt (natural language works) |
| Async complexity | Low | Simple asyncio.run() wrappers |
| SQLite fallback needed | Low | Keep SQLiteKnowledgeStore as KNOWLEDGE_BACKEND=sqlite option |

---

## Verification Plan

### Test 1: Cognee + Groq Basic
```python
import cognee
await cognee.add("Test data about tigers in India")
await cognee.cognify()
results = await cognee.search("What animals are in India?")
# Should return: tigers
```

### Test 2: Agent with Cognee
```bash
KNOWLEDGE_BACKEND=cognee python main.py "raw India wildlife footage"
# Should: search, store results in cognee, cognify
```

### Test 3: Warm Start
```bash
KNOWLEDGE_BACKEND=cognee python main.py "tiger photography tips"
# Should: cognee.search() returns knowledge from Test 2
# Planner receives known channels
```

### Test 4: Graph Visualization
```python
await cognee.visualize_graph("./knowledge_graph.html")
# Open in browser — should show entities and relationships
```

---

## Sources

- [Cognee GitHub (Apache 2.0)](https://github.com/topoteretes/cognee)
- [Cognee LLM Providers Documentation](https://docs.cognee.ai/setup-configuration/llm-providers)
- [Cognee LLM Provider Config — DeepWiki](https://deepwiki.com/topoteretes/cognee/6.1-llm-provider-configuration)
- [Building 100% Local AI Memory with Cognee + Ollama](https://dev.to/chinmay_bhosale_9ceed796b/cognee-with-ollama-3pp8)
- [Choosing the Right LLM for Cognee](https://medium.com/@rosgluk/choosing-the-right-llm-for-cognee-local-ollama-setup-bc257fc4fa58)
- [LiteLLM Groq Provider](https://docs.litellm.ai/docs/providers/groq)
- [Groq + LiteLLM Production Guide](https://console.groq.com/docs/litellm)
- [Cognee LangGraph Integration](https://github.com/topoteretes/cognee-integration-langgraph)
- [Self-Hosting Cognee with Ollama](https://www.glukhov.org/post/2025/12/selfhosting-cognee-quickstart-llms-comparison/)