"""Evaluator node — 5-axis rubric scoring via structured LLM output."""
from __future__ import annotations

import json

from langchain_openai import ChatOpenAI
from langgraph.func import task

from src.config import get_settings
from src.models.prompts import EVALUATOR_PROMPT, EVALUATOR_SYSTEM
from src.models.schemas import EvaluationResult, VideoCandidate


def _candidates_to_json(candidates: list[VideoCandidate], limit: int = 25) -> str:
    """Serialize candidates for the evaluator prompt (truncated for token budget)."""
    # Sort by view count ascending so hidden gems are visible early
    sorted_candidates = sorted(candidates, key=lambda c: c.view_count)[:limit]
    items = []
    for c in sorted_candidates:
        items.append({
            "video_id": c.video_id,
            "title": c.title,
            "channel": c.channel_name,
            "views": c.view_count,
            "likes": c.like_count,
            "published": c.published_at[:10] if c.published_at else "unknown",
            "duration_sec": c.duration_seconds,
            "description": c.description[:300],
            "tags": c.tags[:10],
        })
    return json.dumps(items, indent=2)


@task
def evaluate_results(
    goal: str,
    candidates: list[VideoCandidate],
    preferences: dict,
) -> EvaluationResult:
    """Score all current candidates on a 5-axis rubric."""
    if not candidates:
        return EvaluationResult(
            scores=[],
            satisfaction=1,
            missing_aspects=["No candidates found"],
            suggested_refinements=["Try broader search terms"],
            should_continue=True,
        )

    settings = get_settings()
    llm = ChatOpenAI(
        model=settings.llm_model,
        api_key=settings.openai_api_key,
    ).with_structured_output(EvaluationResult)

    prompt = EVALUATOR_PROMPT.format(
        goal=goal,
        preferences=json.dumps(preferences, indent=2),
        candidates_json=_candidates_to_json(candidates),
    )

    return llm.invoke([
        {"role": "system", "content": EVALUATOR_SYSTEM},
        {"role": "user", "content": prompt},
    ])
