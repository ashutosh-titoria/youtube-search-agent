from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


# --- Planner output ---

class SubGoal(BaseModel):
    """A specific aspect of the user's search goal."""
    aspect: str = Field(description="The dimension being explored, e.g. 'wildlife type', 'region', 'content style'")
    description: str = Field(description="Concrete search direction, e.g. 'Tigers in Ranthambore National Park'")


class QueryPlan(BaseModel):
    """Structured plan produced by the Planner node."""
    sub_goals: list[SubGoal] = Field(description="Decomposition of the user goal into specific sub-goals")
    queries: list[str] = Field(
        description="3-8 diverse YouTube search queries spanning different sub-goals",
        min_length=1,
        max_length=10,
    )
    strategy: Literal["keyword", "channel", "filter", "niche"] = Field(
        description="The search strategy being used this iteration"
    )
    reasoning: str = Field(description="Brief explanation of why these queries were chosen")


# --- Video data ---

class VideoCandidate(BaseModel):
    """Raw video metadata from the YouTube API."""
    video_id: str
    title: str
    channel_name: str
    channel_id: str
    description: str
    view_count: int = 0
    like_count: int = 0
    comment_count: int = 0
    published_at: str = ""
    duration_seconds: int = 0
    thumbnail_url: str = ""
    tags: list[str] = Field(default_factory=list)


# --- Evaluator output ---

class VideoScore(BaseModel):
    """Per-video rubric score on 5 axes."""
    video_id: str
    title: str = ""
    relevance: int = Field(ge=1, le=10, description="How well it matches the user's goal")
    freshness: int = Field(ge=1, le=10, description="How recent or timely the content is")
    production: int = Field(ge=1, le=10, description="Quality of production and presentation")
    uniqueness: int = Field(ge=1, le=10, description="How different from mainstream content")
    authority: int = Field(ge=1, le=10, description="Channel credibility and expertise")
    overall: float = Field(description="Weighted composite score")
    reasoning: str = Field(default="", description="Why this video received this score")


class EvaluationResult(BaseModel):
    """Batch evaluation of all current candidates."""
    scores: list[VideoScore] = Field(description="Individual score for each video")
    satisfaction: int = Field(
        ge=1, le=10,
        description="Overall quality of the result set (1=terrible, 10=perfect)"
    )
    missing_aspects: list[str] = Field(description="What the current results are missing")
    suggested_refinements: list[str] = Field(description="How to improve the next search iteration")
    should_continue: bool = Field(description="Whether another iteration would meaningfully improve results")


# --- Reflector output ---

class ReflectionResult(BaseModel):
    """Self-critique and strategy adaptation."""
    what_worked: list[str] = Field(description="Strategies or queries that yielded good results")
    what_failed: list[str] = Field(description="Strategies or queries that yielded poor results")
    next_strategy: Literal["keyword", "channel", "filter", "niche", "transcript"] = Field(
        description="The strategy to use in the next iteration"
    )
    refined_queries: list[str] = Field(
        description="New queries that address the gaps identified",
        min_length=1,
        max_length=8,
    )
    reasoning: str = Field(description="Explanation of the strategy shift")


# --- Composer output ---

class VideoWithExplanation(BaseModel):
    """A selected video with human-readable explanation."""
    video: VideoCandidate
    score: VideoScore
    why_selected: str = Field(description="Plain-language explanation of why this video was chosen")
    watch_url: str = Field(description="Full YouTube watch URL")


class FinalResult(BaseModel):
    """The complete output returned to the user."""
    videos: list[VideoWithExplanation]
    search_summary: str = Field(description="Brief narrative of the search process")
    iterations_used: int
    total_candidates_evaluated: int
