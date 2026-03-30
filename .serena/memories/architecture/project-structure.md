# Project Structure

```
youtube-search-agent/
├── main.py                    # CLI entry point (format_result, main)
├── requirements.txt           # All dependencies
├── .env.example               # Template for API keys
├── .gitignore                 # Excludes .env, .venv, knowledge.db, knowledge_graph.json
├── CLAUDE.md                  # Project conventions
├── README.md                  # Public documentation
│
├── src/
│   ├── __init__.py
│   ├── config.py              # Pydantic Settings (env-based, extra="ignore")
│   ├── agent.py               # @entrypoint orchestrator — THE core file
│   │
│   ├── models/
│   │   ├── schemas.py         # 9 Pydantic models (QueryPlan, VideoCandidate, VideoScore, EvaluationResult, ReflectionResult, VideoWithExplanation, FinalResult, SubGoal)
│   │   └── prompts.py         # All prompt templates (PLANNER, EVALUATOR, REFLECTOR, COMPOSER)
│   │
│   ├── nodes/
│   │   ├── planner.py         # @task: goal decomposition → diverse query generation
│   │   ├── searcher.py        # @task: thin wrapper for parallel fan-out
│   │   ├── filter.py          # Dedup + avoid terms + channel diversity cap (max 2/channel)
│   │   ├── evaluator.py       # @task: 5-axis rubric scoring via structured output
│   │   ├── reflector.py       # @task: self-critique + strategy switching
│   │   └── composer.py        # Final output formatting with explanations
│   │
│   ├── tools/
│   │   ├── youtube_search.py  # YouTube Data API v3 (2-call pattern: search + details)
│   │   ├── transcript.py      # youtube-transcript-api wrapper (graceful failure)
│   │   └── channel_info.py    # Batch channel metadata fetcher
│   │
│   ├── memory/
│   │   ├── __init__.py        # Exports: BaseKnowledgeStore, SQLiteKnowledgeStore, EmbeddingManager, KnowledgeGraph
│   │   ├── base_store.py      # Abstract interface (ABC) — seam for Cognee migration
│   │   ├── embeddings.py      # Lazy-loaded sentence-transformers singleton with cache
│   │   ├── knowledge_graph.py # NetworkX DiGraph: Video→Channel→Topic→Region with JSON persistence
│   │   ├── knowledge_store.py # SQLite implementation: 6 tables + semantic search + graph composition
│   │   └── user_profile.py    # Legacy InMemoryStore (unused, superseded by knowledge_store)
│   │
│   └── utils/
│       └── dedup.py           # ID + semantic embedding dedup (falls back to SequenceMatcher)
│
├── tests/
│   └── __init__.py
│
└── claudedocs/
    ├── deep-research-report.md          # Original research blueprint
    ├── deep-research-analysis.md        # Critical analysis (scored 4/10)
    ├── knowledge-layer-analysis.md      # Cognee evaluation + 3-stage roadmap
    ├── stage2-implementation-plan.md    # Detailed Stage 2 plan (implemented)
    ├── how-knowledge-layer-works.md     # Real examples of warm start
    └── conversational-agent-plan.md     # Next phase: conversation partner (planned)
```
