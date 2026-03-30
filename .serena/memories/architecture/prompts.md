# Prompt Templates (src/models/prompts.py)

## 4 Prompt Pairs (SYSTEM + USER for each)

### PLANNER (PLANNER_SYSTEM + PLANNER_PROMPT)
- Role: "expert YouTube search strategist who finds hidden gems"
- Includes: few-shot examples of good vs bad queries, YouTube search operator awareness
- Input vars: {goal}, {strategy}, {preferences}, {previous_queries}, {results_summary}, {knowledge_context}
- `<knowledge_context>` section was added in Stage 2 for warm start
- Instructions include: "Use knowledge context if provided — prioritize known-good channels"

### EVALUATOR (EVALUATOR_SYSTEM + EVALUATOR_PROMPT)
- Role: "demanding but fair video content evaluator"
- 5-axis rubric with scoring examples for each level (1, 5, 10)
- Discovery bonus rule: <50K views + relevance>=7 + uniqueness>=7 → +1.0
- Diversity check instruction: flag if all results from same channel
- Input vars: {goal}, {preferences}, {candidates_json}
- Candidates limited to 15 (sorted by view count ascending) for Groq token budget

### REFLECTOR (REFLECTOR_SYSTEM + REFLECTOR_PROMPT)
- Role: "search strategy analyst"
- Strategy switching logic documented in prompt
- Input vars: {goal}, {current_strategy}, {iteration}, {satisfaction}, {missing_aspects}, {suggested_refinements}, {top_videos}, {bottom_videos}, {all_queries}

### COMPOSER (COMPOSER_SYSTEM + COMPOSER_PROMPT)
- Role: "helpful assistant presenting results"
- Generates search_summary + per-video why_selected
- Has fallback in composer.py if LLM call fails
- Input vars: {goal}, {selected_videos_json}, {iterations}, {total_evaluated}
