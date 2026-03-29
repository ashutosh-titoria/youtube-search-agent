"""YouTube Data API v3 wrapper using the essential two-call pattern.

Call 1: search().list()  -> discovers video IDs
Call 2: videos().list()  -> fetches full metadata (statistics, contentDetails)

This gives us view counts, like counts, duration, tags — data that search() alone
does not return.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

import structlog
from googleapiclient.discovery import build
from tenacity import retry, stop_after_attempt, wait_exponential

from src.config import get_settings
from src.models.schemas import VideoCandidate

log = structlog.get_logger()


def _build_client():
    settings = get_settings()
    return build("youtube", "v3", developerKey=settings.youtube_api_key)


def _parse_duration(iso_duration: str) -> int:
    """Convert ISO 8601 duration (PT1H2M30S) to seconds."""
    match = re.match(
        r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso_duration or ""
    )
    if not match:
        return 0
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)
    return hours * 3600 + minutes * 60 + seconds


@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
def search_videos(
    query: str,
    max_results: int = 10,
    order: str = "relevance",
    published_after: str | None = None,
    video_duration: str | None = None,
    video_definition: str | None = None,
    region_code: str | None = None,
    relevance_language: str | None = None,
) -> list[VideoCandidate]:
    """Search YouTube and return fully enriched VideoCandidate objects.

    Uses the two-call pattern:
    1. search().list() to find video IDs
    2. videos().list() to get full metadata including statistics
    """
    client = _build_client()

    # --- Call 1: Search for video IDs ---
    search_params: dict = {
        "q": query,
        "part": "id",
        "type": "video",
        "maxResults": min(max_results, 50),
        "order": order,
    }
    if published_after:
        search_params["publishedAfter"] = published_after
    if video_duration:
        search_params["videoDuration"] = video_duration
    if video_definition:
        search_params["videoDefinition"] = video_definition
    if region_code:
        search_params["regionCode"] = region_code
    if relevance_language:
        search_params["relevanceLanguage"] = relevance_language

    search_response = client.search().list(**search_params).execute()
    video_ids = [
        item["id"]["videoId"]
        for item in search_response.get("items", [])
        if item["id"].get("videoId")
    ]

    if not video_ids:
        log.info("youtube_search.no_results", query=query)
        return []

    # --- Call 2: Get full metadata ---
    videos_response = (
        client.videos()
        .list(
            id=",".join(video_ids),
            part="snippet,statistics,contentDetails",
        )
        .execute()
    )

    candidates = []
    for item in videos_response.get("items", []):
        snippet = item.get("snippet", {})
        stats = item.get("statistics", {})
        content = item.get("contentDetails", {})

        candidates.append(
            VideoCandidate(
                video_id=item["id"],
                title=snippet.get("title", ""),
                channel_name=snippet.get("channelTitle", ""),
                channel_id=snippet.get("channelId", ""),
                description=snippet.get("description", ""),
                view_count=int(stats.get("viewCount", 0)),
                like_count=int(stats.get("likeCount", 0)),
                comment_count=int(stats.get("commentCount", 0)),
                published_at=snippet.get("publishedAt", ""),
                duration_seconds=_parse_duration(content.get("duration", "")),
                thumbnail_url=snippet.get("thumbnails", {})
                .get("high", {})
                .get("url", ""),
                tags=snippet.get("tags", []),
            )
        )

    log.info(
        "youtube_search.done",
        query=query,
        results=len(candidates),
    )
    return candidates
