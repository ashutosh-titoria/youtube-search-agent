"""Reflector node — self-critique and adaptive strategy switching."""
from __future__ import annotations

from langchain_openai import ChatOpenAI
from langgraph.func import task

from src.config import get_settings
from src.models.prompts import REFLECTOR_PROMPT, REFLECTOR_SYSTEM
from src.models.schemas import EvaluationResult, ReflectionResult, VideoScore


def _format_video_scores(scores: list[VideoScore], top: bool, limit: int = 3) -> str:
    """Format top or bottom scoring videos for the reflector prompt."""
    sorted_scores = sorted(scores, key=lambda s: s.overall, reverse=top)[:limit]
    lines = []
    for s in sorted_scores:
        lines.append(f"- \"{s.title}\" (overall={s.overall:.1f}, relevance={s.relevance}, uniqueness={s.uniqueness})")
    return "\n".join(lines) or "None"


@task
def reflect(
    goal: str,
    evaluation: EvaluationResult,
    current_strategy: str,
    iteration: int,
    all_queries: list[str],
) -> ReflectionResult:
    """Analyze what worked/failed and recommend a strategy shift."""
    settings = get_settings()
    llm = ChatOpenAI(
        model=settings.llm_model,
        api_key=settings.openai_api_key,
    ).with_structured_output(ReflectionResult)

    prompt = REFLECTOR_PROMPT.format(
        goal=goal,
        current_strategy=current_strategy,
        iteration=iteration + 1,
        satisfaction=evaluation.satisfaction,
        missing_aspects=", ".join(evaluation.missing_aspects) or "None identified",
        suggested_refinements=", ".join(evaluation.suggested_refinements) or "None",
        top_videos=_format_video_scores(evaluation.scores, top=True),
        bottom_videos=_format_video_scores(evaluation.scores, top=False),
        all_queries="\n".join(f"- {q}" for q in all_queries) or "None",
    )

    return llm.invoke([
        {"role": "system", "content": REFLECTOR_SYSTEM},
        {"role": "user", "content": prompt},
    ])
