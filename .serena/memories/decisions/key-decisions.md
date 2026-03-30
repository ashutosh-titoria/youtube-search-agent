# Key Architecture Decisions

## AD-1: LangGraph Functional API over StateGraph
The original research report used StateGraph with 4 critical bugs (wrong reducer pattern, wrong conditional edge API, direct state mutation, O(n) dedup). Functional API (`@task` + `@entrypoint`) sidesteps all of them. State is plain Python variables. Parallel fan-out is list comprehension + .result().

## AD-2: Direct YouTube API over LangChain wrappers
The two-call pattern (search + details) is mandatory because search().list() doesn't return statistics. LangChain's YouTubeSearchTool hides this and returns only URLs. We need view counts, likes, duration, tags for scoring.

## AD-3: Structured output everywhere
Every LLM call returns a Pydantic model via .with_structured_output(). No string parsing. This eliminates parsing failures and gives rich typed data. Groq/Llama supports this via tool calling.

## AD-4: Groq free tier over paid LLMs
User requirement: zero LLM cost. Tried Anthropic → OpenAI → Gemini (blocked in India) → Groq. Llama 3.3 70B on Groq works, supports structured output, no region restrictions.

## AD-5: SQLite + local embeddings over Cognee
Cognee requires paid LLM for cognify(). SQLite + sentence-transformers gives 80% of the value at zero cost. Abstract BaseKnowledgeStore interface allows Cognee swap later.

## AD-6: Semantic dedup over string similarity
SequenceMatcher (0.80 threshold) misses semantic duplicates like "Tiger Safari" ≈ "Big Cat Experience". Embedding cosine similarity (0.85 threshold) catches these. Falls back to SequenceMatcher if embeddings disabled.

## AD-7: Knowledge graph composition pattern
KnowledgeGraph is injected into SQLiteKnowledgeStore via constructor (not inheritance). Graph operations on BaseKnowledgeStore delegate to the composed graph object. Clean separation.
