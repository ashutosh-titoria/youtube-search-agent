"""
Cognee integration test — validates Groq + fastembed + kuzu stack.

Root cause of March 2026 failure (now fixed):
  cognee/__init__.py calls dotenv.load_dotenv(override=True) on import,
  which overwrites any env vars we set before the import with values from .env.
  Fix: import cognee FIRST, then override env vars (cognee configs are lazy
  via @lru_cache and only instantiated on first call).

Embeddings: fastembed (local BAAI/bge-small-en-v1.5, 384-dim, no API key)
Graph DB:   kuzu (local)
Vector DB:  lancedb (local)

Usage:
    source .venv/bin/activate
    python tests/test_cognee_integration.py
"""
import os
import sys
import asyncio

from dotenv import load_dotenv
load_dotenv()

GROQ_KEY = os.getenv("GROQ_API_KEY", "")
if not GROQ_KEY:
    print("❌ GROQ_API_KEY not found in .env — aborting")
    sys.exit(1)

# ── Import cognee FIRST — its __init__.py calls load_dotenv(override=True) ──
# This overwrites env vars from .env. We set our overrides AFTER.
import cognee
from cognee.modules.search.types import SearchType

# ── Override env vars AFTER cognee import (now safe — configs are lazy) ───
# LLM — Groq via litellm groq/ prefix. CUSTOM provider passes model as-is to litellm.
os.environ["LLM_PROVIDER"] = "custom"
os.environ["LLM_MODEL"] = "groq/llama-3.3-70b-versatile"
os.environ["LLM_API_KEY"] = GROQ_KEY
os.environ["GROQ_API_KEY"] = GROQ_KEY
os.environ["LLM_MAX_COMPLETION_TOKENS"] = "4096"

# Embeddings — fastembed (local, no API key)
os.environ["EMBEDDING_PROVIDER"] = "fastembed"
os.environ["EMBEDDING_MODEL"] = "BAAI/bge-small-en-v1.5"
os.environ["EMBEDDING_DIMENSIONS"] = "384"

# Storage — all local
os.environ["DB_PROVIDER"] = "sqlite"
os.environ["VECTOR_DB_PROVIDER"] = "lancedb"
os.environ["GRAPH_DATABASE_PROVIDER"] = "kuzu"
os.environ["DATA_ROOT_DIRECTORY"] = os.path.abspath(".cognee_test_db")

os.environ["COGNEE_SKIP_CONNECTION_TEST"] = "true"
os.environ["ENABLE_BACKEND_ACCESS_CONTROL"] = "false"

# ── Clear lru_cache so configs re-read our env overrides ──────────────────
# cognee's get_llm_config() and get_embedding_config() use @lru_cache.
# They may have been populated during import before our env vars were set.
from cognee.infrastructure.llm.config import get_llm_config
from cognee.infrastructure.databases.vector.embeddings.config import get_embedding_config
from cognee.infrastructure.databases.vector.embeddings.get_embedding_engine import create_embedding_engine
get_llm_config.cache_clear()
get_embedding_config.cache_clear()
create_embedding_engine.cache_clear()


# ── Test helpers ──────────────────────────────────────────────────────────

def section(title: str):
    print(f"\n{'─' * 60}")
    print(f"  {title}")
    print('─' * 60)

def ok(msg: str):
    print(f"  ✅ {msg}")

def fail(msg: str):
    print(f"  ❌ {msg}")

def info(msg: str):
    print(f"  ℹ  {msg}")


# ── Sample data ──────────────────────────────────────────────────────────

SAMPLE_VIDEO = """YouTube Video: How to Build a Budget Gaming PC in 2024
Channel: Linus Tech Tips (ID: UC0vBXGSyV14uvJ4hECDOl0Q)
Score: 8.5/10 (relevance=9, freshness=8, production=9, uniqueness=7, authority=9)
Views: 2,400,000 | Likes: 87,000 | Duration: 1842s
Published: 2024-03-15
Tags: pc building, budget gaming, hardware, beginners, rtx 4060, amd ryzen
Description: Complete step-by-step guide to building a budget gaming PC under $800.
Covers CPU, GPU, RAM, storage, and case selection for beginners.
Found via strategy: educational_depth
Goal type: budget pc build tutorial
"""

SAMPLE_CHANNEL = """YouTube Channel: Linus Tech Tips
Channel ID: UC0vBXGSyV14uvJ4hECDOl0Q
Topics: pc building, hardware reviews, tech tutorials, budget builds
Average Score: 8.3/10 across 12 videos
Specialty: Clear technical explanations for hardware and PC building
"""

SAMPLE_PREFERENCE = """User Preference: Prefers detailed step-by-step tutorials over quick overviews
Context: pc build tutorials
Reason: 3 high-scoring videos were long-form walkthroughs (>20 min)
"""


# ── Tests ─────────────────────────────────────────────────────────────────

async def test_1_prune_and_reset():
    """Clean state before testing."""
    section("TEST 1 — Reset cognee state")
    try:
        await cognee.prune.prune_system(metadata=True)
        ok("cognee.prune.prune_system() succeeded — clean slate")
    except Exception as e:
        fail(f"prune failed: {e}")
        raise


async def test_2_add():
    """Test cognee.add() — data ingestion, no LLM needed."""
    section("TEST 2 — cognee.add() (data ingestion)")
    try:
        await cognee.add(SAMPLE_VIDEO, dataset_name="youtube_videos")
        ok("Added video document")
        await cognee.add(SAMPLE_CHANNEL, dataset_name="youtube_channels")
        ok("Added channel document")
        await cognee.add(SAMPLE_PREFERENCE, dataset_name="user_preferences")
        ok("Added preference document")
        info("cognee.add() works — no LLM required at this stage")
    except Exception as e:
        fail(f"cognee.add() failed: {e}")
        raise


async def test_3_cognify():
    """Test cognee.cognify() — LLM call to build knowledge graph."""
    section("TEST 3 — cognee.cognify() (LLM + graph construction)")
    info("This calls the LLM (Groq/Llama 3.3 70B) to extract entities and relationships")
    info("Expected ~5-15 seconds")
    try:
        await cognee.cognify()
        ok("cognee.cognify() succeeded — knowledge graph built!")
    except Exception as e:
        fail(f"cognee.cognify() failed: {type(e).__name__}: {e}")
        info("Common causes:")
        info("  - LLM routing error → check LLM_ENDPOINT and LLM_MODEL")
        info("  - JSON parsing error → Groq/Llama structured output issue")
        info("  - Auth error → check GROQ_API_KEY")
        raise


async def test_4_search_chunks():
    """Test cognee.search() with CHUNKS — direct text retrieval."""
    section("TEST 4 — cognee.search() CHUNKS")
    try:
        results = await cognee.search(
            "pc building tutorials for beginners",
            query_type=SearchType.CHUNKS,
        )
        if results:
            ok(f"CHUNKS search returned {len(results)} result(s)")
            for i, r in enumerate(results[:2], 1):
                snippet = str(r)[:120].replace('\n', ' ')
                info(f"  Result {i}: {snippet}...")
        else:
            info("CHUNKS search returned 0 results (empty knowledge base?)")
    except Exception as e:
        fail(f"CHUNKS search failed: {type(e).__name__}: {e}")
        raise


async def test_5_search_graph():
    """Test cognee.search() with GRAPH_COMPLETION — semantic graph traversal."""
    section("TEST 5 — cognee.search() GRAPH_COMPLETION")
    try:
        results = await cognee.search(
            "channels that cover pc hardware and gaming",
            query_type=SearchType.GRAPH_COMPLETION,
        )
        if results:
            ok(f"GRAPH_COMPLETION search returned {len(results)} result(s)")
            for i, r in enumerate(results[:2], 1):
                snippet = str(r)[:120].replace('\n', ' ')
                info(f"  Result {i}: {snippet}...")
        else:
            info("GRAPH_COMPLETION search returned 0 results")
    except Exception as e:
        fail(f"GRAPH_COMPLETION search failed: {type(e).__name__}: {e}")
        raise


async def test_6_search_summary():
    """Test cognee.search() with SUMMARIES — condensed answer."""
    section("TEST 6 — cognee.search() SUMMARIES")
    try:
        results = await cognee.search(
            "what are the user preferences for video style?",
            query_type=SearchType.SUMMARIES,
        )
        if results:
            ok(f"SUMMARIES search returned {len(results)} result(s)")
            snippet = str(results[0])[:200].replace('\n', ' ')
            info(f"  Result: {snippet}...")
        else:
            info("SUMMARIES search returned 0 results")
    except Exception as e:
        fail(f"SUMMARIES search failed: {type(e).__name__}: {e}")
        # Non-fatal — SUMMARIES may not be supported in all configs


# ── Runner ────────────────────────────────────────────────────────────────

async def main():
    print("\n" + "═" * 60)
    print("  COGNEE INTEGRATION TEST")
    print(f"  Groq model : llama-3.3-70b-versatile")
    print(f"  Embeddings : fastembed / BAAI/bge-small-en-v1.5")
    print(f"  Graph DB   : kuzu (local)")
    print(f"  Vector DB  : lancedb (local)")
    print("═" * 60)

    passed = []
    failed = []

    tests = [
        ("prune_and_reset", test_1_prune_and_reset),
        ("add", test_2_add),
        ("cognify", test_3_cognify),
        ("search_chunks", test_4_search_chunks),
        ("search_graph", test_5_search_graph),
        ("search_summary", test_6_search_summary),
    ]

    for name, test_fn in tests:
        try:
            await test_fn()
            passed.append(name)
        except Exception:
            failed.append(name)
            if name in ("prune_and_reset", "add", "cognify"):
                print(f"\n  ⚠️  Critical test '{name}' failed — stopping early")
                break

    section("RESULTS")
    print(f"  Passed: {len(passed)}/{len(tests)}")
    for t in passed:
        ok(t)
    for t in failed:
        fail(t)

    if not failed:
        print("\n  🎉 All tests passed — Cognee + Groq integration works!\n")
    elif "cognify" in failed:
        print("\n  🔧 cognify() blocked — Groq LLM routing issue persists\n")
    else:
        print(f"\n  ⚠️  {len(failed)} test(s) failed\n")


if __name__ == "__main__":
    asyncio.run(main())
