# YouTube Data API v3 Integration

## Two-Call Pattern (src/tools/youtube_search.py)
Essential because `search().list()` does NOT return statistics (views, likes).

1. **Call 1**: `youtube.search().list(q=query, type="video", maxResults=N)` → returns video IDs only
2. **Call 2**: `youtube.videos().list(id=",".join(ids), part="snippet,statistics,contentDetails")` → full metadata

## Search Parameters Supported
- `order`: relevance, date, viewCount
- `videoDuration`: any, short, long
- `videoDefinition`: any, standard, hd
- `regionCode`: country code
- `relevanceLanguage`: language preference
- `publishedAfter`: ISO 8601 timestamp

## VideoCandidate Fields Extracted
video_id, title, channel_name, channel_id, description, view_count, like_count, comment_count, published_at, duration_seconds (parsed from ISO 8601 PT format), thumbnail_url, tags

## API Quota
- Free tier: 10,000 units/day
- Each search costs ~100 units (search) + ~5 units per video (details)
- 5 parallel queries per iteration: ~550 units
- 4 iterations worst case: ~2,200 units
- ~4-5 full searches per day on free tier

## Key: `YOUTUBE_API_KEY` in .env (from Google Cloud Console, YouTube Data API v3 enabled)

## Retry: tenacity with 3 attempts, exponential backoff (1-10s)

## Channel Search (planned but not yet built)
`search().list(channelId=channel_id)` for "explore channel" feature
