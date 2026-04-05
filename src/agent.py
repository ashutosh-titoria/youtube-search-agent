"""Core agent orchestrator — the @entrypoint that wires everything together.

Architecture:
    BEFORE LOOP: Consult knowledge layer for warm start
    For each iteration:
    1. PLAN  — LLM decomposes goal into diverse queries (with knowledge context)
    2. SEARCH — Fan-out all queries in parallel via @task
    3. FILTER — Dedup (semantic if embeddings available) + diversity enforcement
    4. EVALUATE — 5-axis rubric scoring of ALL accumulated candidates
    5. REFLECT — Self-critique and strategy switching (if continuing)
    AFTER LOOP: Persist knowledge (videos, channels, strategies, preferences)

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
    plan = None
    iterations_used = 0

    # ── KNOWLEDGE LAYER INIT ─────────────────────────────────────────
    knowledge = None
    graph = None
    embedding_mgr = None
    knowledge_context = ""

    if settings.enable_knowledge_layer:
        try:
            if settings.use_cognee:
                from src.memory.cognee_store import CogneeKnowledgeStore
                knowledge = CogneeKnowledgeStore(
                    groq_api_key=settings.groq_api_key,
                    data_root=settings.cognee_data_root,
                    cognify_batch_size=settings.cognee_cognify_batch_size,
                )
                log.info("agent.cognee_store_init")
            else:
                from src.memory.knowledge_store import SQLiteKnowledgeStore
                from src.memory.knowledge_graph import KnowledgeGraph

                if settings.enable_embeddings:
                    from src.memory.embeddings import get_embedding_manager
                    embedding_mgr = get_embedding_manager(settings.embedding_model)

                if settings.enable_knowledge_graph:
                    graph = KnowledgeGraph(graph_path=settings.knowledge_graph_path)

                knowledge = SQLiteKnowledgeStore(
                    db_path=settings.knowledge_db_path,
                    embedding_manager=embedding_mgr,
                    graph=graph,
                )

            # Build planner context from accumulated knowledge
            knowledge_context = knowledge.build_planner_context(goal)

            # Override starting strategy if knowledge suggests one
            best_strategy = knowledge.get_best_strategy(goal)
            if best_strategy:
                strategy = best_strategy
                log.info("agent.warm_start", strategy=strategy, context_len=len(knowledge_context))
            elif knowledge_context:
                log.info("agent.knowledge_loaded", context_len=len(knowledge_context))

        except Exception as e:
            log.warning("agent.knowledge_init_failed", error=str(e))
            knowledge = None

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
            knowledge_context=knowledge_context,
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

        # --- 3. FILTER (with semantic dedup if embeddings available) ---
        filtered = filter_candidates(
            new_candidates=batch_results,
            existing_candidates=all_candidates,
            seen_ids=seen_ids,
            preferences=preferences,
            embedding_manager=embedding_mgr,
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

    # ── KNOWLEDGE PERSISTENCE ────────────────────────────────────────
    if knowledge and evaluation:
        try:
            score_map = {s.video_id: s for s in evaluation.scores}

            # Store scored videos and update channel reputation
            for candidate in all_candidates:
                video_score = score_map.get(candidate.video_id)
                if video_score:
                    knowledge.store_video(candidate, video_score, strategy, goal)

                    # Store negative signals for very low-scoring channels
                    if video_score.overall < 3.0:
                        knowledge.store_negative_signal(
                            candidate.channel_id, goal,
                            reason=f"Low score ({video_score.overall:.1f}/10)"
                        )

            # Store strategy effectiveness
            knowledge.store_strategy_result(goal, strategy, evaluation.satisfaction)

            # Extract implicit preferences from high-scoring patterns
            high_scorers = [s for s in evaluation.scores if s.overall >= 8.0]
            if high_scorers:
                high_uniqueness = [s for s in high_scorers if s.uniqueness >= 8]
                if len(high_uniqueness) >= 2:
                    knowledge.store_preference(
                        "Prefers niche, unique content over mainstream",
                        context=goal,
                        reason=f"{len(high_uniqueness)} high-uniqueness videos scored well",
                    )

            # Persist to knowledge graph
            if graph and plan:
                graph.merge_from_search(
                    videos=all_candidates,
                    scores=score_map,
                    sub_goals=plan.sub_goals,
                )

            # Store session metadata
            knowledge.store_session(
                session_id=str(id(result)),
                goal=goal,
                goal_type=goal,
                strategy_used=strategy,
                iterations_used=iterations_used,
                final_satisfaction=evaluation.satisfaction,
                total_candidates=len(all_candidates),
                videos_returned=len(result.videos),
            )

            log.info("agent.knowledge_stored", videos=len(all_candidates))

        except Exception as e:
            log.warning("agent.knowledge_store_failed", error=str(e))

        finally:
            knowledge.close()

    log.info(
        "agent.complete",
        iterations=iterations_used,
        total_candidates=len(all_candidates),
        final_videos=len(result.videos),
    )

    return result