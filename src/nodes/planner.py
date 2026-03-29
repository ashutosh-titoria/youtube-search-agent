"""Planner node — decomposes goals into sub-goals and generates diverse queries."""
from __future__ import annotations

import json

from langchain_groq import ChatGroq
from langgraph.func import task

from src.config import get_settings
from src.models.prompts import PLANNER_PROMPT, PLANNER_SYSTEM
from src.models.schemas import QueryPlan, VideoCandidate


def _summarize_results(candidates: list[VideoCandidate], limit: int = 10) -> str:
    if not candidates:
        return "No results yet — this is the first iteration."
    top = sorted(candidates, key=lambda c: c.view_count)[:limit]
    lines = [f"- \"{c.title}\" by {c.channel_name} ({c.view_count:,} views)" for c in top]
    return "\n".join(lines)


@task
def plan_queries(
    goal: str,
    preferences: dict,
    previous_queries: list[str],
    candidates: list[VideoCandidate],
    strategy: str,
    knowledge_context: str = "",
) -> QueryPlan:
    """Generate a diverse set of YouTube search queries for the given goal."""
    settings = get_settings()
    llm = ChatGroq(
        model=settings.llm_model,
        api_key=settings.groq_api_key,
    ).with_structured_output(QueryPlan)

    prompt = PLANNER_PROMPT.format(
        goal=goal,
        strategy=strategy,
        preferences=json.dumps(preferences, indent=2),
        previous_queries="\n".join(f"- {q}" for q in previous_queries) or "None yet.",
        results_summary=_summarize_results(candidates),
        knowledge_context=knowledge_context or "No prior knowledge available — explore broadly.",
    )

    return llm.invoke([
        {"role": "system", "content": PLANNER_SYSTEM},
        {"role": "user", "content": prompt},
    ])
