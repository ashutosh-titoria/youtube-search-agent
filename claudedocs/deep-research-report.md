# Executive Summary  
LangGraph is a **stateful agent orchestration** framework designed for complex, long-running workflows【98†L91-L100】【106†L299-L304】.  Official docs highlight durable execution and comprehensive memory (both short-term and long-term) as core features【106†L299-L304】【98†L141-L149】.  No existing off-the-shelf “YouTube learning recommender” repo was found, but we identified key components: a YouTube search tool (from LangChain or [youtube-skills] packages) and iterative LLM loops for planning and feedback【94†L88-L97】【112†L290-L299】.  A top candidate is the [youtube-idea-agent] (LangGraph-driven YouTube search/analysis) and the [youtube-skills] repo for search/transcript tools.  We propose a **LangGraph agent loop**: an LLM “Planner” node that generates diverse queries; a “Search” node calling YouTube via an API/tool; a “Filter/Dedup” node to remove repeats; an LLM “Critic” node to judge results against user preferences; and memory to store history.  The agent loops (retrying up to a few times) until results satisfy constraints.  Below we survey relevant resources, then detail a node-by-node LangGraph blueprint, prompt templates, code examples, integration steps, memory schema, evaluation plan, and flow diagrams.

## Top Resources  
We ranked promising projects/templates for adaptation to an agentic YouTube search:  

| Resource (link) | Fit & Adaptation Notes | Key Components / Files | License, Last Update, Maturity |
|---|---|---|---|
| **youtube-idea-agent** (GitHub) – Adil’s fully-autonomous YouTube content agent【72†L298-L307】. Generates search queries, transcripts, videos. *Adapt:* repurpose its YouTube search/query logic for our Planner→Search node. | - Uses LangGraph + GPT-4 for end-to-end content pipeline【72†L298-L307】.<br>- Main files: `main.py` (LangGraph flow), agent modules (transcript, title, video, uploader)【100†L320-L327】【100†L337-L343】. | MIT; last commit Aug 2025; Proto-level (focus on content creation, not tailored to search refinements). |
| **youtube-skills** (GitHub, ZeroPointRepo) – Plug‑and‑play tools for YouTube: search, channel lookup, transcripts【83†L532-L540】【94†L88-L97】. | - Contains Python classes (`YoutubeSearch`, etc.) used as LangGraph-compatible tools【94†L88-L97】.<br>- Key file: `youtube_search.py`. | MIT; updated 2024; MVP (provides ready search tool to integrate). |
| **YT-Videos-Agent** (GitHub, FassihShah) – AI agent pipeline for YouTube shorts creation. | - LangGraph-based pipeline (Planner nodes for transcripts, titles, etc.)【100†L320-L327】.<br>- Useful as example of multi-node LangGraph graph (multiple agent files). | MIT; updated mid-2024; Prototype (focus on generation, includes YouTube API usage). |
| **LangGraph-Agent-Orchestrator** (GitHub, LuisFT) – Conditional StateGraph triage example【112†L290-L299】【112†L307-L311】. | - Shows LangGraph graph with persistent state and conditional edges【112†L290-L299】【112†L307-L311】.<br>- Key files: `main.py` (graph definition with state persistence, cyclic flow). | MIT; last commit Feb 2024; Prototype/demo (customer support agent). |
| **n8n: AI YouTube Trend Finder** (Leonardo G. template) – No-code workflow querying YouTube and LLMs. | - Illustrates looping query generation using Python/AI nodes【51†L76-L84】【51†L121-L129】.<br>- Good example of agentic search in no-code context. | N/A; active; Prototype (visual workflow). |

*Notes:* All above offer **components** for our agent: e.g. YoutubeSearchTool implementations, multi-step LangGraph flows, and memory patterns【112†L290-L299】【112†L307-L311】.  None directly implement an iterative feedback loop for YouTube search, so we will adapt these pieces. 

## LangGraph Agent Blueprint  

### Architecture Overview  
The agent is a **cyclic graph** (unlike a one-pass chain)【92†L281-L288】 with explicit state.  A simplified loop:  
```mermaid
flowchart LR
  User["User Input (Goal)"] --> Planner["Planner (LLM)"]
  Planner --> Search["YouTube Search Node"]
  Search --> Filter["Filter/Dedup Node"]
  Filter --> Critic["Critic (LLM)"]
  Critic -->|“good”| End["Return Results"]
  Critic -->|“bad/refine”| Planner
```  
Each node is a Python function wrapped as a LangGraph node.  We use a `StateGraph` to hold memory【112†L290-L299】. The key nodes: **Planner**, **Search**, **Filter/Dedup**, **Critic**, plus a persistent **state schema**. The Critic’s decision (pass/fail) controls a conditional edge back to the Planner for another iteration (see below).

### State Schema (Memory)  
State tracks user goal and past actions. Example `@dataclass` or TypedDict for LangGraph state:  
```python
class VideoSearchState(TypedDict):
    goal: str
    queries: List[str]
    seen_video_ids: List[str]
    rejected_ids: List[str]
    preferences: Dict[str, Any]
    results: List[Dict]          # current candidate videos
    done: bool
```
- **`queries`**: search queries issued so far. Planner appends new queries【92†L293-L301】.  
- **`seen_video_ids`, `rejected_ids`**: store video IDs to avoid repeats【112†L307-L311】.  
- **`preferences`**: extracted user constraints (e.g. “raw”, location) from the goal.  
- **`results`**: temp list of videos returned this loop.  
- **`done`**: flag set by Critic when satisfactory (to end loop).  
Persistence (InMemorySaver or DB) ensures memory across turns【112†L290-L299】.  

### Node Functions  

- **Planner Node (LLM):** Takes `state.goal`, `state.preferences`, and previous feedback to produce *diverse new search queries*.  
  - *Prompt:* “Generate 3-5 distinct YouTube search queries that match the user’s goal *without repeating previous queries*, avoiding terms in `preferences['avoid']`.”  
  - *Output:* Append queries to `state.queries`.  
  - *Rationale:* By diversifying keywords (locations, synonyms, filters) it combats YouTube’s popularity bias【107†L165-L174】【109†L55-L64】.  
- **Search Node (Tool):** Calls a YouTube API/tool with the latest query.  
  - Implementation: use LangChain’s `YouTubeSearchTool` or zero-point `YoutubeSearch` skill. For example, a custom tool can call Google’s YouTube API to fetch top videos (we can repurpose code from [94] which sorts by date/views)【94†L120-L129】【94†L155-L164】.  
  - *Output:* Set `state.results` to list of video metadata (id, title, description, transcripts, etc).  
- **Filter/Dedup Node:** Pure Python function. It *filters out* videos whose IDs are in `state.seen_video_ids` or `state.rejected_ids`, or that violate constraints (e.g. contain avoid keywords). Also remove near-duplicates (e.g. same title/channel). Append new IDs to `seen_video_ids`.  
- **Critic Node (LLM):** Evaluates `state.results` against the goal and preferences.  
  - *Prompt:* Takes video metadata (titles, snippets) and the user constraints. Outputs whether *any* result is “good enough”, and if not, *why* and *how to refine*. E.g.: 
    > *“The videos returned are too generic or mainstream. Suggest modifying the query to emphasize low-viewcount, handheld footage.”*  
  - If quality is “bad”, Critic sets `state.done=False` and adds to `state.preferences` (e.g. `preferences['avoid'] += ['documentary']`) and tells which direction to search next. If “good”, it sets `state.done=True`.  
  - This loop closure mimics agentic feedback loops in recommender research【107†L165-L174】【109†L55-L64】.  

- **Loop Controller:** LangGraph edges use a conditional from Critic: if `state.done` is `False`, cycle back to Planner; otherwise end and return results to user.  

### Prompt Templates  
We design exact prompts for key steps (planner, critic, output).

```text
Planner Prompt:
User Goal: "{goal}"
Preferences: {preferences}
Previous Queries: {queries}
Generate 3 distinct YouTube search queries to find videos for this goal. Avoid terms: {preferences[avoid]}.
```

```text
Critic Prompt:
User Goal: "{goal}"
Current Results (video titles and snippets): {results}
Preferences: {preferences}
Assess if these videos match the goal. If yes, respond "good". If not, respond "bad" and explain why, then suggest how to refine the query.
```

```text
Composer Prompt (Final Answer):
User Goal: "{goal}"
Top videos: {selected_results}
Provide a concise list of these video URLs with titles, ensuring they meet the user’s preferences.
```

These prompts guide the Planner to diversify queries and the Critic to judge/steer the search, while the Composer formats output.

### Implementation Snippet (LangGraph)  
Below is an example Python snippet building a LangGraph for this agent (MVP v2). This can be copy-pasted into a script after installing `langgraph` and relevant tools:

```python
from langgraph.graph import StateGraph, START, END
from typing import TypedDict, List, Dict

class VideoState(TypedDict):
    goal: str
    preferences: Dict[str, List[str]]
    queries: List[str]
    seen_ids: List[str]
    results: List[Dict]
    done: bool

def planner(state: VideoState):
    # (Call LLM here; pseudo-code:)
    # new_queries = call_llm_generate_queries(...)
    new_queries = ["fake_query1", "fake_query2"]  # placeholder
    state["queries"].extend(new_queries)
    return {}

def search_node(state: VideoState):
    # (Call YouTube Search Tool; pseudo-code:)
    # videos = YoutubeSearchTool(api_key).run(state["queries"][-1])
    videos = [{"id": "vid1", "title": "..."}, {"id": "vid2", "title": "..."}]
    state["results"] = videos
    return {"results": videos}

def filter_node(state: VideoState):
    filtered = []
    for vid in state["results"]:
        vid_id = vid["id"]
        if vid_id in state["seen_ids"]: 
            continue
        state["seen_ids"].append(vid_id)
        filtered.append(vid)
    state["results"] = filtered
    return {"results": filtered}

def critic(state: VideoState):
    # (LLM-based evaluation; pseudo-code:)
    # judgement = call_llm_evaluate(...)
    judgment = {"quality": "bad", "reason": "too mainstream"}
    if judgment["quality"] == "good":
        state["done"] = True
    else:
        # refine preferences, example:
        state["preferences"].setdefault("avoid", []).append("documentary")
        state["done"] = False
    return judgment

# Build LangGraph
graph = StateGraph(VideoState)
graph.add_node(planner)
graph.add_node(search_node)
graph.add_node(filter_node)
graph.add_node(critic)

# Define edges and loop
graph.add_edge(START, "planner")
graph.add_edge("planner", "search_node")
graph.add_edge("search_node", "filter_node")
graph.add_edge("filter_node", "critic")
# If not done, loop back to planner; otherwise end
graph.add_conditional_edge("critic", lambda state: not state["done"], "planner")
graph.add_edge("critic", END)
graph = graph.compile()

# Example invocation:
initial_state = {"goal": "raw India wildlife expedition", "preferences": {"avoid": ["documentary", "popular"]},
                 "queries": [], "seen_ids": [], "results": [], "done": False}
output = graph.invoke(initial_state)
print(output)
```

This blueprint shows how LangGraph nodes correspond to our architecture. Replace the pseudo-calls with real YouTube/LMM API calls (e.g. `YouTubeSearchTool.run`) and LLM prompts to have a working agent.

### Integration Path (YouTube Tools)  
For search, we can plug in either **LangChain’s `YouTubeSearchTool`** or the **youtube-skills** tool. For example, use the custom tool from the Astropome tutorial【94†L120-L129】:  

```python
from langchain_community.tools.youtube.search import YoutubeSearchTool
youtube_tool = YoutubeSearchTool(youtube_api_key="YOUR_KEY")
videos = youtube_tool.run(query=state["queries"][-1], max_results=10)
```

Or use youtube-skills (if not using Google API):  

```python
from youtube_skills.youtube_search import YoutubeSearch
yt_search = YoutubeSearch(api_key=YOUR_API_KEY)
results = yt_search.search_videos(state["queries"][-1])
state["results"] = results
```

In either case, parse the returned JSON into our `results` list (id, title, transcripts, etc) for filtering and critiquing.

### Memory & Persistence  
LangGraph supports saving state across runs【112†L290-L299】. Use a **Checkpointer** or InMemorySaver to persist `state` between user interactions. We can also store sessions in a database. For MVP, in-memory (or SQLite) per session is fine. Focus on storing:
- Seen/rejected video IDs (to avoid repeats)【112†L307-L311】.
- User preferences updated by Critic (style, avoid terms) for future turns.

### Testing & Evaluation  
To evaluate, create test cases mirroring your example frustration scenarios (India wildlife, “raw” footage, etc). Metrics/KPIs:  
- **Iteration Count:** how many loops until success. (Aim ≤2–3)  
- **Repeat Rate:** fraction of repeated videos shown (should be 0%).  
- **Relevance Score:** via manual or LLM evaluation (did final results match goal?).  
- **User Correction:** number of user rejections before success. Lower is better.  
- **Coverage & Diversity:** ensure video list spans multiple channels/formats (track channels diversity).  

Compare against a baseline (one-shot search) to measure improvement. For quantitative metrics, see recommender literature (e.g. user satisfaction, diversity)【107†L165-L174】【109†L55-L64】.  

### Agent Loop Diagram  

```mermaid
flowchart TD
  UserInput-->PlannerNode{"Planner\n(LLM)"}
  PlannerNode-->YouTubeSearch["Search\n(YouTube Tool)"]
  YouTubeSearch-->DedupFilter["Filter/Dedup\n(Logic)"]
  DedupFilter-->CriticNode{"Critic\n(LLM)"}
  CriticNode-->|Not Satisfied|PlannerNode
  CriticNode-->|Satisfied|ReturnOutput["Return\nResults"]
```  

This mermaid flowchart shows the high-level loop: the Critic either ends the loop or redirects back to the Planner for refinement.

### LangGraph Workflow Diagram  

```mermaid
flowchart LR
  START --> planner
  planner --> search
  search --> filter
  filter --> critic
  critic -- done=true --> END
  critic -- done=false --> planner
```

Each node here corresponds to the functions defined above. `planner`, `search`, `filter`, `critic` are the stateful nodes; the conditional edge from `critic` back to `planner` implements the iterative loop【112†L307-L311】.

## Conclusion  
By combining LangGraph’s stateful orchestration【106†L299-L304】【112†L290-L299】 with a YouTube search tool and iterative LLM feedback, we create an **agentic YouTube recommender** that learns user taste and avoids repetition. Key resources include LangGraph’s docs/repos【98†L91-L100】【112†L307-L311】 and YouTube tools【94†L88-L97】. The blueprint above lays out each node, prompts, and code needed for a minimal MVP, with memory for progress tracking and a Critic-driven loop. This design directly addresses the issues seen in your example chat by enforcing diversity, filtering, and self-evaluation in a loop. The next step is to implement this LangGraph graph with actual API calls and evaluate on user scenarios, refining prompts and memory slots as needed.  

**Sources:** Official LangGraph docs and README【98†L91-L100】【106†L299-L304】; relevant GitHub repos【112†L290-L299】【94†L88-L97】; n8n templates【51†L76-L84】【51†L121-L129】; and recent agentic retrieval papers【107†L165-L174】【109†L55-L64】.