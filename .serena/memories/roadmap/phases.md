# Project Roadmap & Phases

## Completed

### Phase 1: Foundation MVP ✅ (branch: master)
- Core agent loop: Plan → Search → Filter → Evaluate → Reflect → Compose
- 6 nodes as @task functions with structured Pydantic output
- YouTube API 2-call pattern for full metadata
- Parallel fan-out search via @task futures
- 5-axis rubric evaluation with discovery bonus
- Adaptive strategy switching (keyword→channel→filter→niche)
- CLI entry point (main.py)
- LangSmith tracing integration

### Phase 2: Knowledge Layer ✅ (branch: feat/stage2-knowledge-layer)
- SQLiteKnowledgeStore: 6 tables with embedding BLOBs
- Local embeddings: sentence-transformers all-MiniLM-L6-v2 (CPU, free)
- NetworkX knowledge graph: Video→Channel→Topic→Region
- Warm start: agent consults knowledge before planning
- Semantic dedup: embedding cosine similarity replaces SequenceMatcher
- Negative signals, preference extraction, session tracking
- Abstract BaseKnowledgeStore interface for Cognee migration

### LLM Swap ✅ (branch: feat/groq-free-llm)
- Switched from OpenAI GPT-4o to Groq Llama 3.3 70B (free)

## Planned

### Phase 3: Conversational Agent (NEXT — plan in claudedocs/conversational-agent-plan.md)
Transform from one-shot search tool to conversation partner:
- LLM-powered intent classification (not regex) via Groq structured output
- Progressive results: show during search, user can stop early
- "More like #2": targeted refinement from specific video (often FREE from knowledge)
- Refine: re-filter existing candidates without new API calls
- Feedback loop: like/dislike trains preferences in real-time
- Channel exploration: "what else does this channel have?"
- Save/export watchlist
- Rich CLI via Python `rich` library
- ~1070 lines new/modified code

### Phase 4: Cognee Integration (FUTURE)
- Swap SQLiteKnowledgeStore for CogneeKnowledgeStore
- Auto-ontology mapping, self-improving graph
- When: multi-user deployment, can afford LLM costs

### Phase 5: Web UI (FUTURE)
- Streamlit or Gradio wrapper over ConversationManager
- Same brain, visual face with thumbnails
- ConversationManager is UI-agnostic by design

## Git Branches
- `master` — Phase 1 MVP + README
- `feat/groq-free-llm` — Groq/Llama swap
- `feat/stage2-knowledge-layer` — Knowledge layer (current HEAD)
- Remote: https://github.com/ashutosh-titoria/youtube-search-agent
