# YouTube Search Agent

An AI-powered YouTube search agent that finds **hidden gems** conventional YouTube search would never surface. Built with LangGraph, it iteratively refines searches, evaluates results on a 5-axis rubric, and adapts its strategy in real-time.

> **"Find me raw India wildlife expedition footage"** — The agent searched 239 candidates across 4 iterations using 4 different strategies, and returned 5 videos with under 515 views each. Videos YouTube's algorithm would never show you.

---

## Why This Exists

YouTube search is broken for power users:

| Problem | What YouTube Does | What This Agent Does |
|---------|-------------------|----------------------|
| **Popularity bias** | Surfaces viral content with millions of views | Discovery bonus rewards high-quality + low-view-count videos |
| **One-shot search** | Single query, take it or leave it | Up to 4 iterations with self-reflection and strategy switching |
| **No understanding** | Keyword matching only | LLM decomposes goals into 5+ targeted sub-goal queries |
| **Repetition** | Shows the same videos repeatedly | Semantic dedup via title similarity + ID tracking |
| **Filter bubble** | Same channels, same style | Diversity enforcement — max 2 videos per channel, min 3 channels |
| **Black box** | No explanation of why results appear | 5-axis rubric scoring with per-video "why selected" explanations |
| **No learning** | Doesn't adapt to your taste | Long-term preference memory across sessions |

---

## How It Works

```
         ┌─────────────────────────────────────────┐
         │            User Goal                     │
         └──────────────┬──────────────────────────┘
                        ▼
         ┌──────────────────────────────┐
    ┌───►│  1. PLANNER (LLM)           │
    │    │  Decompose goal → 5+ queries │
    │    └──────────────┬───────────────┘
    │                   ▼
    │    ┌──────────────────────────────┐
    │    │  2. SEARCH (Parallel Fan-Out)│
    │    │  5 queries simultaneously    │
    │    └──────────────┬───────────────┘
    │                   ▼
    │    ┌──────────────────────────────┐
    │    │  3. FILTER & DEDUP           │
    │    │  Title similarity + diversity │
    │    └──────────────┬───────────────┘
    │                   ▼
    │    ┌──────────────────────────────┐
    │    │  4. EVALUATOR (LLM)          │
    │    │  5-axis rubric scoring       │
    │    └──────────────┬───────────────┘
    │                   │
    │            satisfied? ───yes──► Results
    │                   │
    │                   no
    │                   ▼
    │    ┌──────────────────────────────┐
    │    │  5. REFLECTOR (LLM)          │
    │    │  Self-critique → switch      │
    │    │  strategy for next iteration │
    └────┤  keyword → channel → filter  │
         │  → niche → transcript        │
         └──────────────────────────────┘
```

### Adaptive Strategy Switching

The agent doesn't just retry — it **fundamentally changes its approach** each iteration:

| Iteration | Strategy | What It Does |
|-----------|----------|-------------|
| 1 | **keyword** | Diverse keyword combinations and synonyms |
| 2 | **channel** | Search for niche creators and specific channels |
| 3 | **filter** | Very narrow queries with YouTube API filters |
| 4 | **niche** | Obscure terms, local language, specific locations |

### 5-Axis Evaluation Rubric

Every video is scored individually on:

| Axis | Weight | What It Measures |
|------|--------|-----------------|
| **Relevance** | 35% | How well it matches the user's goal |
| **Uniqueness** | 25% | How different from mainstream content |
| **Freshness** | 15% | How recent the content is |
| **Authority** | 15% | Channel credibility and expertise |
| **Production** | 10% | Quality of production |

**Discovery Bonus**: Videos with <50K views + relevance >=7 + uniqueness >=7 get a +1.0 score boost.

---

## Quick Start

### 1. Clone and Setup

```bash
git clone https://github.com/ashutosh-titoria/youtube-search-agent.git
cd youtube-search-agent

python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure API Keys

```bash
cp .env.example .env
```

Edit `.env` and add your keys:

```env
YOUTUBE_API_KEY=AIza...          # Google Cloud Console → YouTube Data API v3
OPENAI_API_KEY=sk-...            # platform.openai.com → API Keys
```

**Optional** — Enable LangSmith tracing:
```env
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=lsv2_pt_...    # smith.langchain.com → API Keys
LANGCHAIN_PROJECT=youtube-search-agent
```

### 3. Run

```bash
# Interactive mode
python main.py

# Direct query
python main.py "raw India wildlife expedition footage"
```

---

## Example Output

```
======================================================================
  SEARCH COMPLETE — 4 iteration(s), 239 candidates evaluated
======================================================================

Found 5 hidden gems across 4 search strategies.

──────────────────────────────────────────────────────────────────────
  #1  Walking with Tigers in Ranthambore — No Commentary
       Channel:  WildIndia Vlogs (12K subscribers)
       Score:    8.7/10  (rel=9 uniq=9 fresh=8 auth=7 prod=6)
       Views:    23,000  |  Likes: 1,200  |  Published: 2025-11-15
       Duration: 12m 22s
       Why:      Raw handheld footage matching your "expedition" style
                 preference. Low view count but exceptional authenticity.
       Link:     https://youtube.com/watch?v=...
──────────────────────────────────────────────────────────────────────
```

---

## Architecture

```
src/
├── agent.py               # @entrypoint orchestrator — the core loop
├── config.py              # Environment-based settings (Pydantic)
├── models/
│   ├── schemas.py         # 9 Pydantic models — all LLM output is structured
│   └── prompts.py         # Prompt templates with few-shot examples & rubrics
├── nodes/
│   ├── planner.py         # Goal decomposition → diverse query generation
│   ├── searcher.py        # @task wrapper for parallel fan-out search
│   ├── filter.py          # Dedup + avoid terms + channel diversity cap
│   ├── evaluator.py       # 5-axis rubric scoring via structured output
│   ├── reflector.py       # Self-critique + strategy switching
│   └── composer.py        # Explanation-rich final output formatting
├── tools/
│   ├── youtube_search.py  # YouTube Data API v3 (2-call pattern for full metadata)
│   ├── transcript.py      # youtube-transcript-api wrapper
│   └── channel_info.py    # Batch channel metadata fetcher
├── memory/
│   └── user_profile.py    # Long-term taste learning (LangGraph Store)
└── utils/
    └── dedup.py           # ID + title similarity deduplication
```

### Key Design Decisions

| Decision | Why |
|----------|-----|
| **LangGraph Functional API** (`@task`/`@entrypoint`) | Cleaner than StateGraph, native parallel fan-out, automatic checkpointing |
| **Direct YouTube API** (not LangChain wrapper) | 2-call pattern (search + details) gives full metadata including view counts, likes, duration, tags |
| **Structured output everywhere** | Every LLM call returns a Pydantic model via `.with_structured_output()` — zero string parsing |
| **OpenAI GPT-4o** | Configurable via `LLM_MODEL` in `.env` — swap to any LangChain-compatible model |

---

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Agent Framework | [LangGraph](https://github.com/langchain-ai/langgraph) (Functional API) |
| LLM | OpenAI GPT-4o (configurable) |
| YouTube Data | [Google API Python Client](https://github.com/googleapis/google-api-python-client) |
| Transcripts | [youtube-transcript-api](https://github.com/jdepoix/youtube-transcript-api) |
| Structured Output | [Pydantic v2](https://docs.pydantic.dev/) |
| Tracing | [LangSmith](https://smith.langchain.com/) (optional) |
| Retry/Resilience | [Tenacity](https://github.com/jd/tenacity) |
| Logging | [structlog](https://www.structlog.org/) |

---

## Configuration

All settings via `.env`:

| Variable | Default | Description |
|----------|---------|-------------|
| `YOUTUBE_API_KEY` | *required* | Google YouTube Data API v3 key |
| `OPENAI_API_KEY` | *required* | OpenAI API key |
| `LLM_MODEL` | `gpt-4o` | Any LangChain-compatible model ID |
| `MAX_ITERATIONS` | `4` | Max search-evaluate-reflect loops |
| `MAX_RESULTS_PER_QUERY` | `10` | Videos fetched per YouTube query |
| `LANGCHAIN_TRACING_V2` | `true` | Enable LangSmith tracing |
| `LANGCHAIN_API_KEY` | *optional* | LangSmith API key |
| `LANGCHAIN_PROJECT` | `youtube-search-agent` | LangSmith project name |

---

## API Costs

| Resource | Per Search | Daily Free Tier |
|----------|-----------|----------------|
| YouTube API | ~550-2,000 units (depending on iterations) | 10,000 units |
| OpenAI GPT-4o | ~3-12 calls (planner + evaluator + reflector per iteration) | Pay per token |

A typical 4-iteration search costs approximately $0.05-0.15 in OpenAI API fees.

---

## License

MIT
