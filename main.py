"""YouTube Search Agent — CLI entry point.

An AI-powered YouTube search agent that iteratively refines searches,
evaluates results on a 5-axis rubric, and surfaces hidden gems that
conventional YouTube search would never show.
"""
from __future__ import annotations

import sys
import uuid

from dotenv import load_dotenv

load_dotenv()


def format_result(result) -> str:
    """Pretty-print the final result for terminal output."""
    lines = []
    lines.append("")
    lines.append("=" * 70)
    lines.append(f"  SEARCH COMPLETE — {result.iterations_used} iteration(s), "
                 f"{result.total_candidates_evaluated} candidates evaluated")
    lines.append("=" * 70)
    lines.append("")
    lines.append(result.search_summary)
    lines.append("")

    for i, video in enumerate(result.videos, 1):
        v = video.video
        s = video.score
        lines.append(f"{'─' * 70}")
        lines.append(f"  #{i}  {v.title}")
        lines.append(f"       Channel:  {v.channel_name}")
        lines.append(f"       Score:    {s.overall:.1f}/10  "
                     f"(rel={s.relevance} uniq={s.uniqueness} "
                     f"fresh={s.freshness} auth={s.authority} prod={s.production})")
        lines.append(f"       Views:    {v.view_count:,}  |  "
                     f"Likes: {v.like_count:,}  |  "
                     f"Published: {v.published_at[:10] if v.published_at else 'unknown'}")

        duration_min = v.duration_seconds // 60
        duration_sec = v.duration_seconds % 60
        lines.append(f"       Duration: {duration_min}m {duration_sec}s")
        lines.append(f"       Why:      {video.why_selected}")
        lines.append(f"       Link:     {video.watch_url}")
        lines.append("")

    if not result.videos:
        lines.append("  No suitable videos found. Try a more specific goal.")
        lines.append("")

    lines.append("=" * 70)
    return "\n".join(lines)


def main():
    if len(sys.argv) > 1:
        goal = " ".join(sys.argv[1:])
    else:
        print("\n  YouTube Search Agent")
        print("  Find hidden gems that YouTube's algorithm would never show you.\n")
        goal = input("  What are you looking for? > ").strip()

    if not goal:
        print("No goal provided. Exiting.")
        return

    print(f"\n  Searching for: \"{goal}\"")
    print("  This may take 30-60 seconds as the agent iterates...\n")

    from src.agent import youtube_search_agent

    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    result = youtube_search_agent.invoke(goal, config)

    print(format_result(result))


if __name__ == "__main__":
    main()
