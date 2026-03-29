"""Core agent orchestrator — the @entrypoint that wires everything together.

Architecture:
    For each iteration:
    1. PLAN  — LLM decomposes goal into diverse queries
    2. SEARCH — Fan-out all queries in parallel via @task
    3. FILTER — Dedup + diversity enforcement
    4. EVALUATE — 5-axis rubric scoring of ALL accumulated candidates
    5. REFLECT — Self-critique and strategy switching (if continuing)

    Loop terminates when:
    - Evaluation satisfaction >= 8, OR
    - Evaluator sets should_continue=False, OR
    - Max iterations reached
"""
from __future__ import annotations

import structlog
from langgraph.checkpoint.memory import MemorySaver
from langgraph.func import entrypoint

from src.config import get_settings
from src.models.schemas import FinalResult, VideoCandidate
from src.nodes.composer import compose_output
from src.nodes.evaluator import evaluate_results
from src.nodes.filter import filter_candidates
from src.nodes.planner import plan_queries
from src.nodes.reflector import reflect
from src.nodes.searcher import search_youtube

log = structlog.get_logger()

checkpointer = MemorySaver()


@entrypoint(checkpointer=checkpointer)
def youtube_search_agent(goal: str) -> FinalResult:
    """Run the iterative YouTube search agent for a given goal."""
    settings = get_settings()

    # Working state
    all_candidates: list[VideoCandidate] = []
    all_queries: list[str] = []
    seen_ids: set[str] = set()
    preferences: dict = {"avoid": []}
    strategy = "keyword"
    evaluation = None
    iterations_used = 0

    log.info("agent.start", goal=goal, max_iterations=settings.max_iterations)

    for iteration in range(settings.max_iterations):
        iterations_used = iteration + 1
        log.info("agent.iteration", number=iterations_used, strategy=strategy)

        # --- 1. PLAN ---
        plan = plan_queries(
            goal=goal,
            preferences=preferences,
            previous_queries=all_queries,
            candidates=all_candidates,
            strategy=strategy,
        ).result()

        new_queries = plan.queries
        all_queries.extend(new_queries)
        log.info("agent.planned", queries=new_queries, sub_goals=len(plan.sub_goals))

        # --- 2. SEARCH (parallel fan-out) ---
        search_futures = [
            search_youtube(
                query=q,
                max_results=settings.max_results_per_query,
            )
            for q in new_queries
        ]

        batch_results: list[VideoCandidate] = []
        for future in search_futures:
            try:
                batch_results.extend(future.result())
            except Exception as e:
                log.warning("agent.search_failed", error=str(e))

        log.info("agent.searched", raw_results=len(batch_results))

        # --- 3. FILTER ---
        filtered = filter_candidates(
            new_candidates=batch_results,
            existing_candidates=all_candidates,
            seen_ids=seen_ids,
            preferences=preferences,
        )

        seen_ids.update(c.video_id for c in filtered)
        all_candidates.extend(filtered)
        log.info("agent.filtered", kept=len(filtered), total=len(all_candidates))

        if not all_candidates:
            log.warning("agent.no_candidates")
            continue

        # --- 4. EVALUATE ---
        evaluation = evaluate_results(
            goal=goal,
            candidates=all_candidates,
            preferences=preferences,
        ).result()

        log.info(
            "agent.evaluated",
            satisfaction=evaluation.satisfaction,
            should_continue=evaluation.should_continue,
            missing=evaluation.missing_aspects,
        )

        # Check termination
        if evaluation.satisfaction >= 8 or not evaluation.should_continue:
            log.info("agent.satisfied", iteration=iterations_used)
            break

        # --- 5. REFLECT (only if continuing) ---
        if iteration < settings.max_iterations - 1:
            reflection = reflect(
                goal=goal,
                evaluation=evaluation,
                current_strategy=strategy,
                iteration=iteration,
                all_queries=all_queries,
            ).result()

            strategy = reflection.next_strategy
            # Merge reflection insights into preferences
            if reflection.what_failed:
                for failure in reflection.what_failed:
                    if "avoid" not in failure.lower():
                        continue
                log.info(
                    "agent.reflected",
                    next_strategy=strategy,
                    reasoning=reflection.reasoning[:100],
                )

    # --- 6. COMPOSE ---
    if evaluation is None:
        from src.models.schemas import EvaluationResult
        evaluation = EvaluationResult(
            scores=[],
            satisfaction=1,
            missing_aspects=["No evaluation performed"],
            suggested_refinements=[],
            should_continue=False,
        )

    result = compose_output(
        goal=goal,
        candidates=all_candidates,
        evaluation=evaluation,
        iterations_used=iterations_used,
    )

    log.info(
        "agent.complete",
        iterations=iterations_used,
        total_candidates=len(all_candidates),
        final_videos=len(result.videos),
    )

    return result
