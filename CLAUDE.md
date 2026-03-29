# YouTube Search Agent

## Overview
AI-powered YouTube search agent that iteratively refines searches using LangGraph's Functional API (`@task` + `@entrypoint`). Surfaces hidden gems through multi-axis rubric scoring, parallel fan-out search, and adaptive strategy switching.

## Architecture
- **Framework**: LangGraph Functional API (NOT StateGraph)
- **LLM**: Anthropic Claude via `langchain-anthropic`
- **YouTube**: Direct `google-api-python-client` with 2-call pattern (search + details)
- **Structured Output**: All LLM calls use `with_structured_output(PydanticModel)`

## Key Files
- `src/agent.py` — Core orchestrator (@entrypoint)
- `src/models/schemas.py` — All Pydantic models (structured LLM output)
- `src/models/prompts.py` — All prompt templates
- `src/nodes/` — Agent nodes (planner, searcher, filter, evaluator, reflector, composer)
- `src/tools/` — YouTube API, transcript, channel info wrappers

## Conventions
- All LLM interactions return Pydantic models — no string parsing
- YouTube search uses 2-call pattern (search.list + videos.list) for full metadata
- Nodes are `@task` functions for parallel execution
- Agent loop: Plan → Search (parallel) → Filter → Evaluate → Reflect → loop or finish

## Running
```bash
cp .env.example .env  # Fill in API keys
source .venv/bin/activate
python main.py
```

## Environment
- Python 3.11+
- Dependencies in requirements.txt
- Requires: YOUTUBE_API_KEY, ANTHROPIC_API_KEY in .env
