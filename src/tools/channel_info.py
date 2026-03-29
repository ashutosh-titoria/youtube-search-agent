"""Fetch channel metadata for authority scoring."""
from __future__ import annotations

import structlog
from googleapiclient.discovery import build
from tenacity import retry, stop_after_attempt, wait_exponential

from src.config import get_settings

log = structlog.get_logger()


class ChannelInfo:
    """Lightweight channel metadata used by the evaluator."""

    def __init__(
        self,
        channel_id: str,
        title: str,
        subscriber_count: int,
        video_count: int,
        description: str,
    ):
        self.channel_id = channel_id
        self.title = title
        self.subscriber_count = subscriber_count
        self.video_count = video_count
        self.description = description


@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
def fetch_channel_info(channel_ids: list[str]) -> dict[str, ChannelInfo]:
    """Batch-fetch channel metadata for a list of channel IDs."""
    if not channel_ids:
        return {}

    settings = get_settings()
    client = build("youtube", "v3", developerKey=settings.youtube_api_key)

    # YouTube API allows up to 50 IDs per call
    unique_ids = list(set(channel_ids))[:50]

    response = (
        client.channels()
        .list(
            id=",".join(unique_ids),
            part="snippet,statistics",
        )
        .execute()
    )

    result = {}
    for item in response.get("items", []):
        cid = item["id"]
        snippet = item.get("snippet", {})
        stats = item.get("statistics", {})
        result[cid] = ChannelInfo(
            channel_id=cid,
            title=snippet.get("title", ""),
            subscriber_count=int(stats.get("subscriberCount", 0)),
            video_count=int(stats.get("videoCount", 0)),
            description=snippet.get("description", ""),
        )

    log.info("channel_info.fetched", count=len(result))
    return result
