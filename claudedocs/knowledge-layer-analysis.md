# Knowledge Layer Analysis: Cognee & Knowledge Graph Approaches for the YouTube Search Agent

**Date**: 2026-03-29
**Status**: Research & Architecture Decision
**Context**: Evaluating whether Cognee (or similar knowledge graph tooling) should be integrated into the YouTube Search Agent to enable persistent learning and cross-session intelligence.

---

## Table of Contents

1. [Executive Summary](#executive-summary)
2. [The Core Problem](#the-core-problem)
3. [What is Cognee](#what-is-cognee)
4. [How a Knowledge Graph Changes the Agent](#how-a-knowledge-graph-changes-the-agent)
5. [Cognee Fit Analysis](#cognee-fit-analysis)
6. [Alternative Approaches](#alternative-approaches)
7. [Three-Stage Implementation Roadmap](#three-stage-implementation-roadmap)
8. [Architecture Design](#architecture-design)
9. [Quantified Impact Analysis](#quantified-impact-analysis)
10. [Decision Matrix](#decision-matrix)
11. [Recommendation](#recommendation)
12. [Sources](#sources)

---

## Executive Summary

The YouTube Search Agent currently treats every search as a cold start — search #21 is as blind as search #1. A knowledge graph approach (as pioneered by Cognee) would transform the agent from a "smart search tool" into a "personal discovery assistant that gets smarter with every use."

**Verdict**: The *concepts* behind Cognee are exactly what this project needs. The *product* Cognee is premature for the current stage due to its paid LLM dependency and infrastructure overhead. A three-stage approach is recommended: start with SQLite persistence (zero cost), evolve to local embeddings (still free), then migrate to Cognee when the project scales.

---

## The Core Problem

### Current Agent Weaknesses

| Weakness | Impact | Root Cause |
|----------|--------|-----------|
| Every search starts cold | 4 iterations needed every time, ~60s per search | No persistent memory |
| No accumulated knowledge | 239 videos found, then discarded | InMemoryStore lost on restart |
| Flat preferences | "prefers amateur footage" — no context | String-based storage, not relational |
| No channel reputation | Can't recommend known-good channels | No channel tracking across searches |
| Fixed strategy order | Always keyword→channel→filter→niche | No learning about what works for what |
| No cross-search intelligence | "Kerala birds" doesn't benefit from "Jim Corbett wildlife" | No topic/entity relationships |

### What This Costs the User

- **Time**: 4 iterations (60s) every search, even for topics the agent has seen before
- **Quality**: Iteration 1 always produces generic results, even for repeated domains
- **API budget**: Full YouTube API quota used every time (could be reduced with cached knowledge)
- **Experience**: Agent feels stateless — no sense of "getting to know you"

---

## What is Cognee

### Overview

Cognee is an open-source AI memory engine that transforms data into a living knowledge graph. It provides retrieval and reasoning capabilities for AI agents, enabling them to learn and adapt from feedback over time.

**Website**: https://www.cognee.ai
**GitHub**: https://github.com/topoteretes/cognee
**LangGraph Integration**: https://github.com/topoteretes/cognee-integration-langgraph
**Funding**: $7.5M seed (led by Pebblebed)

### How It Works

```
Raw Data → cognee.add() → Data Ingestion
                              ↓
                        cognee.cognify() → Knowledge Graph Construction
                              ↓
                     Entities + Relationships + Embeddings
                              ↓
                        cognee.search() → Semantic Retrieval
```

**Two-step process**:
1. `cognee.add()` — imports data without rebuilding the graph
2. `cognee.cognify()` — reconstructs the knowledge graph with entities, relationships, and embeddings (requires LLM calls)

### Core Capabilities

| Capability | Description |
|-----------|-------------|
| **Automatic ontology mapping** | Understands that "Jim Corbett" IS a national park, IS in Uttarakhand, HAS tigers |
| **Self-improving accuracy** | Learns from feedback, auto-tunes retrieval over time |
| **Cross-entity reasoning** | Can answer "What channels in India produce amateur wildlife content?" by graph traversal |
| **Session isolation** | Per-user memory with multi-tenant support |
| **38+ data type ingestion** | PDF, docs, audio, images, SQL — not just text |
| **Semantic search** | Natural language queries over the knowledge graph |

### Integration Ecosystem

| Category | Supported |
|----------|-----------|
| **Vector DBs** | Qdrant, LanceDB, Milvus, Redis |
| **LLMs** | OpenAI, Gemini, Llama, Anyscale |
| **Graph DBs** | NetworkX, Kuzu, Neo4j, FalkorDB (17+) |
| **Data Warehouses** | Databricks, BigQuery, Snowflake |
| **Agentic Frameworks** | LangGraph, LangChain (12+ integrations) |

### LangGraph Integration (cognee-integration-langgraph)

```bash
pip install cognee-integration-langgraph
```

```python
from cognee_integration_langgraph import get_sessionized_cognee_tools

add_tool, search_tool = get_sessionized_cognee_tools("user-123")
agent = create_agent("openai:gpt-4o-mini", tools=[add_tool, search_tool])

# Store knowledge
await agent.ainvoke({"messages": [
    HumanMessage(content="Remember: WildIndia Vlogs produces excellent amateur wildlife content")
]})

# Retrieve knowledge
response = await agent.ainvoke({"messages": [
    HumanMessage(content="What channels produce wildlife content in India?")
]})
```

**Key details**:
- Provides `add_tool` and `search_tool` as LangGraph-compatible tools
- Session-scoped (per-user isolation via session_id)
- Async-only (requires `await agent.ainvoke()`)
- Stores data in cognee's knowledge graph with embeddings
- Queries semantically — not keyword matching

---

## How a Knowledge Graph Changes the Agent

### Current Architecture: Stateless Linear Loop

```
User Goal → Plan (blind) → Search → Filter → Evaluate → Reflect → repeat 4x
                                                                      ↓
                                                              Results (discarded)
```

Every search starts from zero. No accumulated intelligence.

### Knowledge-Graph Architecture: Graph-Informed Reasoning

```
User Goal → Query Knowledge Graph → Informed Plan → Search → Filter → Evaluate
                ↓                                                        ↓
    "WildIndia Vlogs covers                                    Store results
     Indian wildlife"                                          in graph
    "channel strategy works                                        ↓
     for wildlife goals"                                    Graph grows
    "user prefers amateur"                                   smarter
                ↓
        Iteration 1 is already
        HIGH QUALITY
```

### Concrete Example

**Search #1**: "raw India wildlife expedition footage"
- Agent starts cold, runs 4 iterations, finds WildIndia Vlogs, Roaming Jungles, etc.
- **With knowledge layer**: Stores findings in graph

**Search #5**: "tiger photography tips India"
- **Without knowledge layer**: Starts cold again, 4 iterations
- **With knowledge layer**: Graph knows WildIndia Vlogs → India wildlife → amateur footage → tigers. Agent starts with known-good channels. 1-2 iterations.

**Search #15**: "Kerala backwater birds amateur footage"
- **Without knowledge layer**: Still cold, no connection to past searches
- **With knowledge layer**: Graph connects Kerala → India → wildlife → amateur footage preference. Knows "channel" strategy works best for Indian wildlife. Starts warm, high-quality results in iteration 1.

### The Fundamental Shift

| Aspect | Without Knowledge Graph | With Knowledge Graph |
|--------|------------------------|---------------------|
| Search #1 | Cold start | Cold start (same) |
| Search #5 | Cold start | Warm start |
| Search #20 | Cold start | Hot start — most queries partially answered from graph |
| Strategy selection | Fixed order every time | Learned: "channel works for wildlife" |
| Channel discovery | Re-discovered every search | Known channels suggested immediately |
| User preferences | Flat strings, lost on restart | Rich contextual graph, persistent |
| Value over time | Constant | Compounds — every search makes future searches better |

---

## Cognee Fit Analysis

### Where Cognee Excels (vs Manual Implementation)

| Feature | Manual (SQLite) | Cognee |
|---------|----------------|--------|
| Ontology mapping | Must define manually | Automatic from data |
| Relationship discovery | Explicit SQL relations only | Discovers implicit connections |
| Self-improvement | Must code feedback loops | Built-in auto-tuning |
| Semantic search | Needs embedding pipeline | Native capability |
| Multi-user isolation | Must implement sessions | Built-in session scoping |
| Data type flexibility | Custom parsers needed | 38+ types supported |

### Where Cognee is a Poor Fit (for this project, now)

| Concern | Detail | Severity |
|---------|--------|----------|
| **Requires paid LLM** | `cognee.cognify()` needs OpenAI for graph construction. Conflicts with free Groq setup. | **BLOCKER** |
| **Async-only** | Current agent is sync LangGraph. Would need architectural changes. | **MODERATE** |
| **Designed for unstructured data** | Cognee shines with PDFs/docs. Our data is already structured JSON from YouTube API. | **LOW** |
| **Dependency weight** | Brings many transitive dependencies for a CLI tool. | **LOW** |
| **Overkill for single-user** | Session isolation, multi-tenant features unused. | **LOW** |
| **Embedding costs** | Even with local models, cognify() requires LLM calls for entity extraction. | **MODERATE** |

### The Blocker

The user specifically chose Groq (free tier) to avoid LLM costs. Cognee's `cognify()` operation requires LLM calls to:
1. Extract entities from data
2. Build relationships between entities
3. Generate embeddings for semantic search

This reintroduces the paid API dependency through the back door.

---

## Alternative Approaches

### Level 1: SQLite Persistence (Zero Cost)

**What it does**: Agent remembers videos, channels, strategies, and preferences across restarts.

**Implementation**: ~300 lines of Python, SQLite standard library (no new dependencies).

```python
# After each search, persist findings
knowledge.store_video(video, score=8.7, strategy="channel", goal_type="wildlife")
knowledge.store_channel_reputation("WildIndia Vlogs", topic="wildlife", avg_score=8.5)
knowledge.store_strategy_result("wildlife", strategy="channel", satisfaction=8)

# Before next search, consult knowledge
known_channels = knowledge.get_known_channels(topic="wildlife")  # ["WildIndia Vlogs", ...]
best_strategy = knowledge.get_best_strategy(goal_type="wildlife")  # "channel"
preferences = knowledge.get_user_preferences(context="wildlife")  # ["prefers amateur footage"]
```

**What it can do**:
- Remember every video ever seen (with scores)
- Track channel reputation per topic
- Learn which strategies work for which goal types
- Store contextual user preferences
- Survive restarts

**What it can't do**:
- Semantic search ("find channels similar to WildIndia Vlogs")
- Discover implicit relationships
- Auto-improve its understanding

**Cost**: Zero. SQLite is in Python standard library.

### Level 2: SQLite + Local Embeddings (Still Zero Cost)

**What it adds**: Semantic understanding via local embedding model.

**Implementation**: ~200 additional lines. Requires `sentence-transformers` (free, runs on CPU).

```python
# Semantic search over past knowledge
similar_channels = knowledge.semantic_search("amateur wildlife footage India")
# → Returns channels with semantically similar content, even if keywords differ

# Semantic dedup
is_duplicate = knowledge.is_semantically_similar(new_video, existing_videos)
# → Understands "Tiger Safari Ranthambore" ≈ "Ranthambore Big Cat Experience"
```

**What it adds over Level 1**:
- Semantic search over accumulated knowledge
- Better dedup (semantic similarity, not just title matching)
- Relationship discovery via embedding proximity
- "Find similar" recommendations

**What it can't do**:
- Auto-ontology mapping
- Self-improving graph structure
- Complex multi-hop reasoning

**Cost**: Zero (model runs locally on CPU). ~500MB disk for the embedding model.

### Level 3: Cognee Integration (When Project Scales)

**When to upgrade**:
- Project becomes multi-user (web UI, API)
- Need to ingest video transcripts as documents at scale
- Want auto-ontology mapping across thousands of videos
- Can afford LLM costs for graph construction
- Enterprise deployment needed

---

## Three-Stage Implementation Roadmap

### Stage 1: SQLite Knowledge Store (NOW)

**Goal**: Agent remembers and learns across sessions.

**Timeline**: Hours to implement.

**Files to create/modify**:
- `src/memory/knowledge_store.py` — SQLite-backed knowledge store
- `src/agent.py` — Consult knowledge before planning, store results after search
- `src/nodes/planner.py` — Receive known channels and best strategy as context

**Schema**:

```sql
-- Every video the agent has ever seen
CREATE TABLE videos (
    video_id TEXT PRIMARY KEY,
    title TEXT,
    channel_id TEXT,
    channel_name TEXT,
    view_count INTEGER,
    score REAL,
    found_via_strategy TEXT,
    goal_type TEXT,
    found_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Channel reputation per topic
CREATE TABLE channels (
    channel_id TEXT,
    channel_name TEXT,
    topic TEXT,
    avg_score REAL,
    times_seen INTEGER DEFAULT 1,
    PRIMARY KEY (channel_id, topic)
);

-- Which strategies work for which goals
CREATE TABLE strategies (
    goal_keywords TEXT,
    strategy TEXT,
    avg_satisfaction REAL,
    times_used INTEGER DEFAULT 1,
    PRIMARY KEY (goal_keywords, strategy)
);

-- User preferences with context
CREATE TABLE preferences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    preference TEXT,
    context TEXT,
    reason TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

**Agent modification**:

```python
@entrypoint(checkpointer=checkpointer)
def youtube_search_agent(goal: str) -> FinalResult:
    knowledge = KnowledgeStore()

    # WARM START: consult knowledge before planning
    known_channels = knowledge.get_known_channels(goal)
    best_strategy = knowledge.get_best_strategy(goal)
    past_preferences = knowledge.get_user_preferences(goal)

    strategy = best_strategy or "keyword"  # Start with what worked before

    # ... existing loop ...

    # PERSIST: store findings after search
    for candidate in all_candidates:
        knowledge.store_video(candidate, evaluation, strategy, goal)
    knowledge.store_strategy_result(goal, strategy, evaluation.satisfaction)

    return result
```

### Stage 2: Local Embeddings (SOON)

**Goal**: Semantic understanding of accumulated knowledge.

**Timeline**: Days to implement.

**Additional dependency**: `sentence-transformers` (free, runs on CPU)

**What changes**:
- Videos and channels stored with embeddings
- Planner receives semantically similar past results, not just keyword matches
- Dedup uses embedding cosine similarity
- "Find channels similar to X" becomes possible

### Stage 3: Cognee Migration (WHEN SCALING)

**Goal**: Full knowledge graph with auto-learning.

**Trigger conditions**:
- Multi-user deployment
- 1000+ videos in knowledge base
- Need auto-ontology mapping
- Can afford LLM costs for cognify()

**Migration path**:
- Replace `KnowledgeStore` implementation with `CogneeKnowledgeStore`
- Same interface, different backend
- Agent code unchanged

---

## Architecture Design

### Abstraction Layer (Future-Proof)

The key design principle: build behind an interface so the backend can be swapped.

```python
# src/memory/knowledge_store.py

from abc import ABC, abstractmethod

class BaseKnowledgeStore(ABC):
    """Abstract interface for the agent's knowledge layer.

    Implementations:
    - SQLiteKnowledgeStore (Stage 1) — local, zero cost
    - EmbeddingKnowledgeStore (Stage 2) — adds semantic search
    - CogneeKnowledgeStore (Stage 3) — full knowledge graph
    """

    @abstractmethod
    def store_video(self, video, score, strategy, goal_type): ...

    @abstractmethod
    def store_channel_reputation(self, channel_id, name, topic, score): ...

    @abstractmethod
    def store_strategy_result(self, goal_type, strategy, satisfaction): ...

    @abstractmethod
    def store_preference(self, preference, context, reason): ...

    @abstractmethod
    def get_known_channels(self, topic) -> list: ...

    @abstractmethod
    def get_best_strategy(self, goal_type) -> str | None: ...

    @abstractmethod
    def get_user_preferences(self, context) -> list[str]: ...

    @abstractmethod
    def get_known_videos(self, topic, min_score) -> list: ...
```

### Data Flow with Knowledge Layer

```
                    ┌──────────────────────┐
                    │   Knowledge Store     │
                    │   (SQLite / Cognee)   │
                    └──────┬───────┬────────┘
                     read  │       │ write
                    ┌──────▼──┐ ┌──▼────────┐
                    │ Before  │ │ After     │
                    │ Search  │ │ Search    │
                    └────┬────┘ └────┬──────┘
                         │           │
    User Goal ──► [Consult Graph] ──► [Plan] ──► [Search] ──► [Filter]
                    │                                            │
                    │ known channels                              │
                    │ best strategy                               │
                    │ user preferences                            ▼
                    │                                        [Evaluate]
                    │                                            │
                    │                                            ▼
                    │                                     [Store Results]
                    │                                      in Knowledge
                    │                                            │
                    └────────────────────────────────────────────┘
                              Knowledge grows with every search
```

---

## Quantified Impact Analysis

### Performance Projections

| Metric | Without Knowledge | With Stage 1 | With Stage 2 | With Stage 3 (Cognee) |
|--------|-------------------|-------------|-------------|----------------------|
| Avg iterations (search #1) | 4 | 4 | 4 | 4 |
| Avg iterations (search #10) | 4 | 2-3 | 1-2 | 1-2 |
| Avg iterations (search #50) | 4 | 1-2 | 1 | 1 |
| Time per search (mature) | ~60s | ~30s | ~15s | ~15s |
| YouTube API calls saved | 0% | 30% | 50% | 60% |
| LLM calls saved | 0% | 25% | 40% | 50% |
| Cold start quality | Low | Medium | High | High |
| Cross-domain discovery | None | Basic | Good | Excellent |
| Implementation cost | N/A | ~300 LOC | ~500 LOC | pip install |
| Infrastructure cost | None | None | None | LLM API costs |

### Value Curve

```
Agent Intelligence
      ▲
      │                                    ╭── Stage 3 (Cognee)
      │                              ╭────╯
      │                        ╭────╯
      │                   ╭───╯────────────── Stage 2 (Embeddings)
      │              ╭───╯
      │         ╭───╯
      │    ╭───╯───────────────────────────── Stage 1 (SQLite)
      │   ╱
      │  ╱
      │ ╱──────────────────────────────────── Current (no memory)
      │╱
      └──────────────────────────────────────► Number of searches
       1    5    10   20   50   100
```

The key insight: value **compounds**. Every search makes future searches better. Without a knowledge layer, the curve is flat — the agent never improves.

---

## Decision Matrix

| Factor | SQLite (Stage 1) | Embeddings (Stage 2) | Cognee (Stage 3) |
|--------|-------------------|---------------------|-------------------|
| **Cost** | Free | Free | Requires paid LLM |
| **Infrastructure** | None (file-based) | None (CPU inference) | External services |
| **Implementation time** | Hours | Days | Hours (pip install) |
| **Maintenance** | Minimal | Low | Moderate |
| **Semantic understanding** | None (keyword only) | Good (local embeddings) | Excellent (full graph) |
| **Auto-learning** | Manual feedback loops | Embedding-based | Automatic ontology |
| **Multi-user** | Manual implementation | Manual implementation | Built-in isolation |
| **Scalability** | Thousands of videos | Tens of thousands | Millions |
| **Groq compatibility** | Full | Full | Partial (needs LLM for cognify) |
| **Migration effort** | N/A | Low (additive) | Low (swap backend) |

---

## Recommendation

### Immediate (Now): Build Stage 1

- **SQLite persistence** behind an abstract `KnowledgeStore` interface
- Agent consults knowledge before planning, stores results after search
- Zero additional cost, zero new dependencies
- **Expected impact**: 50% reduction in iterations for repeated domains

### Near-term (Next iteration): Add Stage 2

- **Local embeddings** via `sentence-transformers` for semantic search
- Better dedup, "find similar" channels, semantic preference matching
- Still zero API cost (runs on CPU)
- **Expected impact**: High-quality iteration 1 for familiar domains

### Future (When scaling): Migrate to Stage 3

- Swap `SQLiteKnowledgeStore` for `CogneeKnowledgeStore`
- Same interface, full knowledge graph backend
- Appropriate when: multi-user, 1000+ videos, can afford LLM costs
- **Expected impact**: Auto-improving ontology, cross-domain reasoning

### Design Principle

> Build the simple version now, but behind an abstraction layer so Cognee can drop in later without rewriting the agent.

---

## Sources

- [Cognee Official Website](https://www.cognee.ai/)
- [Cognee Documentation](https://docs.cognee.ai/)
- [Cognee LangGraph Integration — Blog](https://www.cognee.ai/blog/integrations/langgraph-cognee-integration-build-langgraph-agents-with-persistent-cognee-memory)
- [Cognee LangGraph Integration — GitHub](https://github.com/topoteretes/cognee-integration-langgraph)
- [Cognee LangGraph Integration — PyPI](https://libraries.io/pypi/cognee-integration-langgraph)
- [Cognee LangGraph Integration — DeepWiki](https://deepwiki.com/topoteretes/cognee-integration-langgraph)
- [Cognee MCP Announcement](https://www.cognee.ai/blog/cognee-news/introducing-cognee-mcp)