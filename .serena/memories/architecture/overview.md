# YouTube Search Agent — Architecture Overview

## What It Is
AI-powered YouTube search agent that finds hidden gems conventional YouTube search would never surface. Uses iterative search with LLM-driven evaluation, parallel query execution, and long-term taste learning.

## Tech Stack
- **Framework**: LangGraph Functional API (`@task` + `@entrypoint`) — NOT StateGraph
- **LLM**: Groq / Llama 3.3 70B Versatile (free tier, no cost)
- **YouTube**: Direct `google-api-python-client` with 2-call pattern (search + videos.list for full metadata)
- **Structured Output**: All LLM calls use `ChatGroq.with_structured_output(PydanticModel)` — zero string parsing
- **Embeddings**: sentence-transformers all-MiniLM-L6-v2 (local CPU, 384-dim, free)
- **Knowledge Graph**: NetworkX DiGraph with JSON persistence
- **Persistence**: SQLite (6 tables) for videos, channels, strategies, preferences
- **Tracing**: LangSmith (optional, configured via env vars)
- **Logging**: structlog (structured JSON)
- **Retry**: tenacity with exponential backoff on all external API calls

## Core Loop (src/agent.py)
```
BEFORE LOOP: Consult knowledge layer (warm start)
FOR EACH ITERATION (max 4):
  1. PLAN  — LLM decomposes goal into diverse queries (with knowledge context)
  2. SEARCH — Fan-out all queries in parallel via @task
  3. FILTER — Semantic dedup (embeddings) + diversity enforcement
  4. EVALUATE — 5-axis rubric scoring of ALL accumulated candidates
  5. REFLECT — Self-critique and strategy switching
AFTER LOOP: Persist knowledge (videos, channels, strategies, preferences)
```

## 5-Axis Evaluation Rubric
- Relevance (35%) — goal match
- Uniqueness (25%) — niche vs mainstream
- Freshness (15%) — recency
- Authority (15%) — channel credibility
- Production (10%) — quality
- Discovery bonus: +1.0 for <50K views + relevance>=7 + uniqueness>=7

## Strategy Switching
keyword → channel → filter → niche → transcript (adaptive per iteration)
