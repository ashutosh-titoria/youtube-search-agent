"""Composer node — formats final results with per-video explanations."""
from __future__ import annotations

import json

from langchain_openai import ChatOpenAI

from src.config import get_settings
from src.models.prompts import COMPOSER_PROMPT, COMPOSER_SYSTEM
from src.models.schemas import (
    EvaluationResult,
    FinalResult,
    VideoCandidate,
    VideoScore,
    VideoWithExplanation,
)


def compose_output(
    goal: str,
    candidates: list[VideoCandidate],
    evaluation: EvaluationResult,
    iterations_used: int,
) -> FinalResult:
    """Build the final user-facing result with explanations.

    Selects top-scoring videos and generates why_selected explanations.
    """
    # Match scores to candidates
    score_map: dict[str, VideoScore] = {s.video_id: s for s in evaluation.scores}

    # Sort by overall score descending, take top 10
    scored_candidates = [
        (c, score_map[c.video_id])
        for c in candidates
        if c.video_id in score_map
    ]
    scored_candidates.sort(key=lambda x: x[1].overall, reverse=True)
    top = scored_candidates[:10]

    if not top:
        return FinalResult(
            videos=[],
            search_summary="No suitable videos found after searching.",
            iterations_used=iterations_used,
            total_candidates_evaluated=len(candidates),
        )

    # Build selected videos JSON for the composer LLM
    selected_json = []
    for candidate, score in top:
        selected_json.append({
            "video_id": candidate.video_id,
            "title": candidate.title,
            "channel": candidate.channel_name,
            "views": candidate.view_count,
            "likes": candidate.like_count,
            "published": candidate.published_at[:10] if candidate.published_at else "unknown",
            "duration_sec": candidate.duration_seconds,
            "score": {
                "overall": score.overall,
                "relevance": score.relevance,
                "uniqueness": score.uniqueness,
                "freshness": score.freshness,
                "authority": score.authority,
                "production": score.production,
            },
            "score_reasoning": score.reasoning,
        })

    settings = get_settings()
    llm = ChatOpenAI(
        model=settings.llm_model,
        api_key=settings.openai_api_key,
    ).with_structured_output(FinalResult)

    prompt = COMPOSER_PROMPT.format(
        goal=goal,
        selected_videos_json=json.dumps(selected_json, indent=2),
        iterations=iterations_used,
        total_evaluated=len(candidates),
    )

    try:
        result = llm.invoke([
            {"role": "system", "content": COMPOSER_SYSTEM},
            {"role": "user", "content": prompt},
        ])
        return result
    except Exception:
        # Fallback: build result without LLM explanations
        videos = []
        for candidate, score in top:
            videos.append(
                VideoWithExplanation(
                    video=candidate,
                    score=score,
                    why_selected=score.reasoning,
                    watch_url=f"https://www.youtube.com/watch?v={candidate.video_id}",
                )
            )
        return FinalResult(
            videos=videos,
            search_summary=f"Found {len(videos)} videos across {iterations_used} iterations.",
            iterations_used=iterations_used,
            total_candidates_evaluated=len(candidates),
        )
