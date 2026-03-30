# Pydantic Models (src/models/schemas.py)

## Planner Output
- **SubGoal**: aspect (str), description (str)
- **QueryPlan**: sub_goals (list[SubGoal]), queries (list[str] 1-10), strategy (Literal["keyword","channel","filter","niche"]), reasoning (str)

## Video Data
- **VideoCandidate**: video_id, title, channel_name, channel_id, description, view_count, like_count, comment_count, published_at, duration_seconds, thumbnail_url, tags

## Evaluator Output
- **VideoScore**: video_id, title, relevance (1-10), freshness (1-10), production (1-10), uniqueness (1-10), authority (1-10), overall (float), reasoning (str, default="")
- **EvaluationResult**: scores (list[VideoScore]), satisfaction (1-10), missing_aspects (list[str]), suggested_refinements (list[str]), should_continue (bool)

## Reflector Output
- **ReflectionResult**: what_worked, what_failed (list[str]), next_strategy (Literal[...]), refined_queries (list[str] 1-8), reasoning (str)

## Composer Output
- **VideoWithExplanation**: video (VideoCandidate), score (VideoScore), why_selected (str), watch_url (str)
- **FinalResult**: videos (list[VideoWithExplanation]), search_summary (str), iterations_used (int), total_candidates_evaluated (int)

## Key Design Decision
- VideoScore.reasoning has `default=""` because Groq/Llama sometimes skips it
- All other required fields are enforced by Pydantic validation
- All LLM calls use `.with_structured_output(Model)` — zero string parsing anywhere
