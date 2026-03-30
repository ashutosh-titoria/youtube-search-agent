# Known Issues & Gotchas

## YouTube API
- **Quota exhaustion**: 10,000 units/day free tier. Heavy testing day can exhaust by afternoon. Resets midnight Pacific.
- **HttpError retries**: When quota is hit, all search calls fail with 429. Agent continues gracefully (logs warning, returns 0 results).
- **Solution**: Get a second API key from a different Google Cloud project, or wait for quota reset.

## Groq/Llama
- **VideoScore.reasoning often empty**: Llama 3.3 skips the optional `reasoning` field to save tokens. Made default="" to prevent Pydantic validation failure.
- **Evaluator output truncation**: With too many candidates (>20), Groq may truncate the structured output. Evaluator batch limited to 15 candidates.
- **Rate limits**: 30 RPM on free tier. Not usually a problem since parallel fan-out is YouTube API calls (not LLM). Agent makes ~3 LLM calls per iteration.

## Knowledge Layer
- **First-run model download**: sentence-transformers downloads all-MiniLM-L6-v2 (~80MB) on first embed() call. Logged but may surprise user.
- **PyTorch size**: Installed CPU-only PyTorch to avoid 2GB CUDA download. Command: `pip install torch --index-url https://download.pytorch.org/whl/cpu`
- **knowledge.db and knowledge_graph.json in .gitignore**: These are per-user runtime data, not committed.

## Gemini (attempted, failed)
- Google Gemini free tier is blocked in India (limit: 0 for all metrics)
- Key from AI Studio AND Google Cloud Console both failed
- Can list models but cannot generate content
- Abandoned in favor of Groq

## Environment
- Python 3.11 required (LangGraph needs 3.10+). Original venv was 3.8, recreated.
- Python 3.11 available at `/usr/bin/python3.11`
- venv at `.venv/` with CPU-only PyTorch

## UserProfile (src/memory/user_profile.py)
- Legacy file using LangGraph InMemoryStore
- NEVER actually used in agent.py — superseded by SQLiteKnowledgeStore
- Kept for reference but can be deleted
