"""Searcher node — thin @task wrapper enabling parallel fan-out."""
from __future__ import annotations

from langgraph.func import task

from src.models.schemas import VideoCandidate
from src.tools.youtube_search import search_videos


@task
def search_youtube(
    query: str,
    max_results: int = 10,
    order: str = "relevance",
    published_after: str | None = None,
    video_duration: str | None = None,
    region_code: str | None = None,
) -> list[VideoCandidate]:
    """Search YouTube for a single query. Multiple instances run in parallel via fan-out."""
    return search_videos(
        query=query,
        max_results=max_results,
        order=order,
        published_after=published_after,
        video_duration=video_duration,
        region_code=region_code,
    )
