# Cognee Evaluation — When to Migrate

## What Cognee Is
AI memory engine that transforms data into a living knowledge graph. Open source, $7.5M seed funding. Has a dedicated LangGraph integration: `pip install cognee-integration-langgraph`.

## Why NOT Now
1. **cognee.cognify() requires paid LLM** — user needs free setup
2. **Designed for unstructured data** (PDFs, docs) — our data is structured JSON from YouTube API
3. **Async-only** — would need architectural changes
4. **Enterprise features unused** — multi-tenant isolation, compliance not needed for CLI tool

## When to Migrate (Stage 3)
- Project becomes multi-user (web UI, API)
- 1000+ videos in knowledge base
- Need auto-ontology mapping
- Can afford LLM costs for cognify()
- Enterprise deployment needed

## Migration Path
- Replace SQLiteKnowledgeStore with CogneeKnowledgeStore (same BaseKnowledgeStore interface)
- Agent code unchanged — just swap the backend via config
- One-time data migration script: read SQLite → cognee.add() + cognee.cognify()

## Integration Package
```
pip install cognee-integration-langgraph
Tools: add_tool (store), search_tool (semantic retrieval)
Session isolation via get_sessionized_cognee_tools(user_id)
```

## Detailed analysis: claudedocs/knowledge-layer-analysis.md
