"""Fetch video transcripts via youtube-transcript-api (no API key needed)."""
from __future__ import annotations

import structlog
from youtube_transcript_api import YouTubeTranscriptApi

log = structlog.get_logger()


def fetch_transcript(
    video_id: str, languages: list[str] | None = None
) -> str | None:
    """Return the full transcript text for a video, or None on failure.

    Gracefully handles videos without transcripts — this is expected and
    should never crash the agent.
    """
    try:
        api = YouTubeTranscriptApi()
        transcript = api.fetch(video_id, languages=languages or ["en"])
        text = " ".join(snippet.text for snippet in transcript)
        log.info("transcript.fetched", video_id=video_id, length=len(text))
        return text
    except Exception:
        log.info("transcript.unavailable", video_id=video_id)
        return None
