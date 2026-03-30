# Cognee Prototype Results (2026-03-30) — BLOCKED

## What We Tested
Cognee v0.5.5 + Groq/Llama 3.3 70B via LiteLLM custom provider.

## Results

| Test | Result | Issue |
|------|--------|-------|
| cognee.add() | PASSED | Data ingestion works (no LLM needed) |
| cognee.cognify() | FAILED | Cognee strips `groq/` prefix → LiteLLM gets bare model name → can't route |
| cognee.search() | Not reached | Depends on cognify |
| NetworkX graph | NOT SUPPORTED | Cognee v0.5.5 requires Kuzu, Neo4j, or Neptune (not NetworkX) |
| Connection test | FAILED | Custom provider not supported for health check (skip via COGNEE_SKIP_CONNECTION_TEST=true) |
| nest_asyncio | WORKS | Solves the async-inside-LangGraph problem |

## Root Cause
```
litellm.BadRequestError: LLM Provider NOT provided. 
You passed model=llama-3.3-70b-versatile
```
Cognee's custom provider strips the `groq/` prefix before passing to LiteLLM. LiteLLM needs `groq/llama-3.3-70b-versatile` to route to Groq API.

## Env Config That Was Used
```
LLM_PROVIDER=custom
LLM_MODEL=groq/llama-3.3-70b-versatile
LLM_API_KEY=<groq_key>
COGNEE_SKIP_CONNECTION_TEST=true
ENABLE_BACKEND_ACCESS_CONTROL=false
DB_PROVIDER=sqlite
VECTOR_DB_PROVIDER=lancedb
GRAPH_DATABASE_PROVIDER=kuzu
```

## Decision: KEEP Custom Stage 2 Knowledge Layer
Our SQLite + sentence-transformers + NetworkX implementation (750 lines) works perfectly with Groq free tier. Cognee integration is blocked until:
1. Cognee adds official Groq support (preserves LiteLLM prefix)
2. OR we set up Ollama locally (Cognee + Ollama is documented and works)
3. OR Cognee fixes the custom provider's model name handling

## Branch
`feat/cognee-integration` — has the plan doc but no working code. Not merged.
