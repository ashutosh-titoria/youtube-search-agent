# Test Results & Verified Behavior

## Successful Searches Run

### Search 1: "raw India wildlife expedition footage" (OpenAI GPT-4o)
- 4 iterations, keyword→channel→filter→niche
- 239 candidates evaluated
- 5 results, all under 515 views (discovery bonus working)
- Top: "Indian Nilgai Aggressive Battle" (514 views, 7.6/10)

### Search 2: "restricted zones Jim Corbett National Park" (OpenAI GPT-4o)
- 4 iterations, 134 candidates
- Top: "Thrilling Trekking in Tiger Territory" (1,363 views, 7.2/10)
- #2: "HIDDEN PLACE IN JIM CORBETT" (1,141 views, 6.1/10)

### Search 3: Same Jim Corbett query (Groq/Llama 3.3)
- 4 iterations, 159 candidates
- Top: "Kunkhet Valley Hidden Paradise" (80 views, 8.2/10)
- #3: "JIM CORBETT HIDDEN AMOTA WATERFALL" (8 views!, 7.8/10)

### Search 4: "raw India wildlife footage" (Groq + Knowledge Layer)
- Knowledge layer active: `knowledge_store.init embeddings=True graph=True`
- Embedding model loaded on first filter call (lazy loading works)
- 57 candidates evaluated
- After search: 397 graph nodes, 907 edges stored
- YouTube API quota hit on iterations 2-4 (daily limit)

### Search 5: "hidden jungle trails trekking Indian national parks" (warm start test)
- `agent.warm_start context_len=736 strategy=filter` — WARM START CONFIRMED
- Planner generated queries including known channels: "Saurabh Rajput", "Abhinandan Sharma", "Aparupa Dey"
- YouTube API fully exhausted — 0 results returned (quota, not code issue)

## Unit Tests Passed
- All Pydantic schema validation ✓
- Dedup: title similarity catches near-duplicates ✓
- Dedup: distinct titles pass through ✓
- Filter: channel diversity cap (5 same-channel → 2 kept) ✓
- Filter: avoid terms filtering ✓
- UserProfile: store and retrieve preferences ✓
- Full import chain: agent → all nodes → all tools ✓
- CLI output formatting: format_result() produces clean output ✓
- Embeddings: cosine similarity (tiger safari vs big cat = 0.584, tiger vs python = 0.111) ✓
- Embeddings: cache working, batch working, serialization round-trip ✓
- KnowledgeStore: strategy learning, channel reputation, build_planner_context ✓
- KnowledgeGraph: node/edge creation, topic traversal ✓
