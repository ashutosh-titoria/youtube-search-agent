# The Human-First Plan: From Search Tool to Conversation Partner

**Date**: 2026-03-29
**Status**: Detailed Plan
**Core Insight**: The agent is technically impressive but treats humans like API consumers. The transformation: stop being a search tool, start being a curator you can TALK to.

---

## The Problem in One Sentence

A human searching for "raw India wildlife footage" doesn't want to submit a query, wait 60 seconds in silence, and receive a wall of text. They want a **conversation** — to be heard, to give feedback, to explore, to refine, and to discover.

---

## What "Good" Looks Like — Full Interaction Example

```
┌──────────────────────────────────────────────────────────────────┐
│  YouTube Search Agent                                            │
│  Your personal video curator — tell me what you're looking for.  │
└──────────────────────────────────────────────────────────────────┘

You: wildlife in India

Agent: That's a broad topic. To find you hidden gems, quick question:
       Are you looking for a specific animal (tigers, elephants, birds)
       or open to all wildlife?

You: tigers, but raw footage not documentaries

Agent: Got it — raw amateur tiger footage from India.
       Searching...

       ── Iteration 1 (keyword) ─────────────────────────────────
       ✓ 6 queries → 48 videos found → 35 after dedup

       Top 3 so far:

       #1  Unbelievable Tiger Footage!                    ⭐ 8.2/10
           Abhinandan Sharma · 2.1K views · Mar 2023 · 19s
           Raw handheld close encounter in Ranthambore

       #2  Striped Hyena Encounter — Unseen Wildlife      ⭐ 8.1/10
           Saurabh Rajput · 142 views · Dec 2023 · 3m 13s
           Amateur footage near Harishchandragad — true hidden gem

       #3  Kaziranga Field Test — Wildlife Photography     ⭐ 8.1/10
           Aparupa Dey · 297K views · Jul 2024 · 24m
           High-quality but not amateur — professional field test

       Keep searching for more? (Enter=yes, 'done'=stop, or give feedback)

You: more like #2, that's exactly what I want

Agent: Focusing on: amateur footage, rare encounters, low view count,
       niche creators like Saurabh Rajput...

       ── Targeted Search ───────────────────────────────────────
       ✓ Found 3 similar from past knowledge (no API needed!)
       ✓ 4 more from YouTube search

       #4  Night Encounter with Indian Wolf — Raw          ⭐ 8.4/10
           ForestWalker · 89 views · Feb 2024 · 5m 12s
           Handheld footage, zero commentary, exactly your style

       #5  Leopard Hunt at Dusk — Caught on Phone          ⭐ 8.0/10
           Jungle Tales · 234 views · Sep 2023 · 2m 44s
           Phone camera, real encounter, unedited

       #6  Sloth Bear vs Cobra — Raw Amateur Footage       ⭐ 7.8/10
           WildernessHiker · 567 views · Jan 2024 · 4m 18s
           Trekking footage, accidental wildlife encounter

You: love #4 and #6. save them. what else does ForestWalker have?

Agent: Saved #4 and #6 to your watchlist! ✓
       Noted: you prefer amateur encounters with rare animals.

       Exploring "ForestWalker" channel...
       They have 31 videos. Most relevant to you:

       #7  Midnight Jungle Walk — Pench Tiger Reserve      ⭐ 8.1/10
           ForestWalker · 156 views · Nov 2023 · 18m
           Long-form night walk, ambient sounds only

       #8  Wild Elephant Herd Crossing — No Commentary     ⭐ 7.6/10
           ForestWalker · 342 views · Aug 2023 · 7m
           Handheld footage of elephant crossing in Western Ghats

You: save #7. I'm done with wildlife. find me hidden waterfalls in India

Agent: Saved #7! Your watchlist has 3 videos.
       Switching to: hidden waterfalls in India.
       (Keeping your style preference: amateur, raw, no commentary)
       Searching...
```

**This is the product.** Not a search tool — a curator you talk to.

---

## Architecture: Three Layers

### Layer 1: Conversation Engine (the brain)

```
┌─────────────────────────────────────────────────────────┐
│  ConversationManager                                     │
│                                                          │
│  State (per session):                                    │
│  ├── current_results: list[VideoWithExplanation]         │
│  ├── all_candidates: list[VideoCandidate] (raw pool)     │
│  ├── session_preferences: dict (evolves during convo)    │
│  ├── watchlist: list[VideoCandidate]                     │
│  ├── conversation_history: list[Message]                 │
│  └── last_search_context: SearchContext                  │
│                                                          │
│  Core method:                                            │
│  ├── process_input(user_text) → AgentResponse            │
│  │   ├── classify intent                                 │
│  │   ├── route to handler                                │
│  │   └── return structured response                      │
│  │                                                       │
│  Intent handlers:                                        │
│  ├── _handle_new_search(goal)                            │
│  ├── _handle_more_like(video_number)                     │
│  ├── _handle_refine(instruction)                         │
│  ├── _handle_feedback(liked, disliked)                   │
│  ├── _handle_explore_channel(channel_name)               │
│  ├── _handle_save(video_numbers)                         │
│  ├── _handle_export()                                    │
│  └── _handle_clarification(answer)                       │
└─────────────────────────────────────────────────────────┘
```

### Layer 2: Interaction Modes (what the user can do)

| Mode | Trigger | What Happens | API Cost |
|------|---------|-------------|----------|
| **New Search** | Any search-like text | Full agent loop with clarification | YouTube + LLM |
| **More Like This** | "more like #2" | Knowledge search first, then targeted YouTube search | Maybe free |
| **Refine** | "shorter" / "more amateur" | Re-filter existing candidates, or targeted new search | Often free |
| **Feedback** | "love #1" / "skip #3" | Updates session + permanent preferences | Free |
| **Explore Channel** | "explore this channel" | Fetch channel's videos, score relevance | YouTube only |
| **Save** | "save #1 #3" | Add to session watchlist | Free |
| **Export** | "export" / "my watchlist" | Output watchlist as formatted list | Free |
| **Goal Clarification** | Agent asks, user answers | Refines search parameters | Free |

### Layer 3: Presentation (how it looks)

**Rich CLI** using Python `rich` library:

```
┌─ #1 ─────────────────────────────────────────── ⭐ 8.2/10 ─┐
│  Unbelievable Tiger Footage!                                 │
│  📺 Abhinandan Sharma · 👁 2.1K views · 📅 Mar 2023 · ⏱ 19s │
│  Raw handheld close encounter in Ranthambore                 │
│  🔗 https://youtube.com/watch?v=gtX27e_Asoo                 │
└──────────────────────────────────────────────────────────────┘
```

Color coding:
- ⭐ 8-10: Green (excellent)
- ⭐ 6-7: Yellow (good)
- ⭐ 4-5: Dim (mediocre)
- View count < 1K: Bold (hidden gem indicator)

---

## Detailed Feature Design

### Feature 1: Goal Clarification Dialogue

**When**: User's goal is vague (< 5 words, or missing key dimensions)

**How**: Instead of asking 4 questions at once, ask ONE focused question based on what's most ambiguous.

```python
class GoalClarifier:
    """Identifies what's missing from a vague goal and asks ONE question."""

    DIMENSIONS = {
        "subject": "What specifically? (e.g., tigers, cooking, tech reviews)",
        "style": "What style? (raw/amateur, documentary, vlog, no commentary)",
        "region": "Any specific region or location?",
        "duration": "Duration preference? (short clips, long-form, any)",
        "freshness": "Recent content or any time period?",
    }

    def needs_clarification(self, goal: str) -> bool:
        """Returns True if the goal is too vague."""
        # Short goals or very generic terms need clarification

    def get_question(self, goal: str) -> str:
        """Returns ONE natural-language question about the most ambiguous dimension."""
```

**Decision**: Use pattern matching + word count, NOT LLM call. Keep it free and instant.

**Example flow**:
```
"wildlife" → too vague → "Any specific animal or region?"
"raw India wildlife" → has subject + region + style → no clarification needed
"videos" → extremely vague → "What kind of videos are you looking for?"
```

---

### Feature 2: Progressive Results (Mid-Search Feedback)

**The biggest UX win.** Don't make humans wait 60 seconds.

**Current flow**:
```
User submits query → [60 second black hole] → wall of 10 results
```

**New flow**:
```
User submits query
  → Iteration 1 completes (~15s)
  → Show top 3 results
  → Ask: "Keep searching? Or good enough?"
  → User says "keep going" or gives feedback
  → Iteration 2 uses feedback to improve
  → Show updated top 5
  → ...
```

**Implementation**: Simple print + input between iterations.

```python
# Inside the agent loop, after evaluation:
if iteration > 0 and all_candidates:
    display_top_results(all_candidates, evaluation, limit=3 + iteration)

    response = prompt_user(
        "Keep searching? (Enter=yes, 'done'=stop, or give feedback): "
    )

    if response.lower() in ('done', 'stop', 'enough', 'good'):
        break
    elif response.strip():
        # User gave feedback — parse and adjust
        feedback = parse_mid_search_feedback(response)
        if feedback.liked_numbers:
            # Focus next iteration on similar videos
            adjust_preferences_from_liked(feedback.liked_numbers)
        if feedback.refinement:
            # Add constraints
            preferences.update(parse_refinement(feedback.refinement))
```

**Key design**: The agent loop ALREADY runs in iterations. We just add a print+input between iterations. Zero architectural change.

---

### Feature 3: "More Like This" (The Killer Feature)

**When**: User says "more like #2", "#2 is perfect", "similar to #2"

**Three-step process**:

```
Step 1: Extract what makes video #2 special
  → Channel: Saurabh Rajput
  → Style: amateur, handheld, low production
  → Topic: rare wildlife encounter
  → Score profile: uniqueness=9, relevance=8
  → View count: 142 (hidden gem)

Step 2: Search knowledge base FIRST (free, instant)
  → Embed video #2's title + description
  → Cosine similarity search against all 57 stored videos
  → Return any with similarity > 0.6 that weren't already shown

Step 3: If not enough from knowledge, run mini search
  → Generate 3-5 targeted queries based on extracted qualities
  → Run 1-2 iterations only (not full 4)
  → Score against the "style" of video #2
```

**Why this is the killer feature**:
- It captures what users ACTUALLY do: see something good, want more
- Often answers from knowledge base WITHOUT any API call
- When it does search, queries are laser-focused (not generic)
- User feels heard — specific feedback → specific results

---

### Feature 4: Refine from Existing Candidates

**When**: User says "shorter", "more amateur", "different channels", "less mainstream"

**Key insight**: We already have 57+ candidates in memory. Many refinements can be answered by RE-FILTERING existing data, not making new API calls.

```python
def _handle_refine(self, instruction: str):
    # Parse refinement into filter adjustments
    adjustments = parse_refinement(instruction)
    # e.g., {"max_duration": 300, "max_views": 10000}

    # Re-filter existing candidates
    filtered = apply_filters(self.all_candidates, adjustments)

    if len(filtered) >= 3:
        # Enough results from existing pool — no API call!
        re_scored = re_evaluate(filtered, adjustments)
        return format_results(re_scored, "Re-filtered from existing results:")
    else:
        # Need new search with tighter constraints
        return self._handle_new_search(goal_with_refinement)
```

**Common refinements and how they map**:

| User Says | Filter Applied | Needs API? |
|-----------|---------------|-----------|
| "shorter" / "under 5 min" | duration_seconds < 300 | No |
| "longer" / "10+ minutes" | duration_seconds > 600 | No |
| "less mainstream" / "more niche" | view_count < 10000 | No |
| "more recent" | published_at > 1 year ago | No |
| "different channels" | exclude channels already shown | No |
| "more amateur" | score_production < 6 | Maybe |
| "about elephants instead" | different topic | Yes (new search) |

**Most refinements are FREE** — just re-filtering existing data.

---

### Feature 5: Feedback That Trains Preferences

**When**: User says "love #1", "perfect", "#3 is not what I wanted", "skip #4"

**What happens**:

```
Positive feedback ("love #1"):
  → Extract qualities of #1 (amateur, low-views, specific channel)
  → Store in session preferences: {style: "amateur", prefer_low_views: true}
  → Store in knowledge layer: preference("Prefers amateur footage", "wildlife", "user said 'love' for low-view amateur video")
  → Future searches in this session AND future sessions benefit

Negative feedback ("skip #3"):
  → Note what was wrong: maybe too mainstream (297K views)
  → Store: avoid_similar = true for this video's profile
  → If channel repeatedly gets negative feedback → store_negative_signal()
  → DON'T show similar videos in future iterations
```

**Critical**: Feedback updates BOTH session state (immediate effect) AND knowledge layer (long-term learning).

---

### Feature 6: Channel Exploration

**When**: User says "explore this channel", "what else does ForestWalker have?"

```python
def _handle_explore_channel(self, channel_identifier: str):
    # Resolve channel (from name in results, or search)
    channel_id = resolve_channel(channel_identifier)

    # Fetch channel's videos via YouTube API
    # search().list(channelId=..., order="date", maxResults=20)
    channel_videos = youtube_search.search_by_channel(channel_id, max_results=20)

    # Score relevance to user's current interests
    scored = evaluate_channel_videos(channel_videos, self.session_preferences)

    # Present top 5 most relevant
    return format_results(scored[:5], f"Best from {channel_name} for you:")
```

**YouTube API method**: Already have the infrastructure. Just need `search().list(channelId=channel_id)` — a new parameter for the existing search tool.

---

### Feature 7: Save & Export Watchlist

**When**: User says "save #1 #3", "export", "show my watchlist"

```python
class Watchlist:
    """Simple session watchlist with export."""

    videos: list[VideoWithExplanation]

    def add(self, video_numbers: list[int]):
        """Add videos by their display number."""

    def remove(self, video_numbers: list[int]):
        """Remove from watchlist."""

    def display(self):
        """Show current watchlist."""

    def export_markdown(self) -> str:
        """Export as markdown with links."""
        # ## My Watchlist
        # 1. [Title](url) — Channel · Views · Why selected
        # 2. ...

    def export_urls(self) -> str:
        """Export just URLs (for sharing)."""
```

---

## Intent Classification — LLM-Powered (Free via Groq)

Since we have a free LLM (Groq/Llama 3.3 70B), **use it for everything**. No brittle regex. The LLM understands natural language, handles compound intents, resolves ambiguity, and extracts structured parameters — all in a single call.

### Why LLM Over Pattern Matching

| Input | Regex Would Do | LLM Understands |
|-------|---------------|----------------|
| "that second one was amazing, save it and find more like it" | Fail (too complex) | FEEDBACK_POSITIVE(#2) + SAVE(#2) + MORE_LIKE(#2) |
| "I want something similar but not as long" | Maybe REFINE? | MORE_LIKE(last) + REFINE(shorter) |
| "forget wildlife, show me cooking videos from India" | NEW_SEARCH | NEW_SEARCH + context_shift detected |
| "the Saurabh Rajput one" | Fail (no number) | Resolves to #2 from context |
| "nah" | NEGATIVE? which video? | FEEDBACK_NEGATIVE (all current results) |
| "yo this is fire 🔥" | Fail | FEEDBACK_POSITIVE |

### Structured Output for Intent

```python
class ParsedIntent(BaseModel):
    """LLM parses every user input into this structure."""

    intent: Literal[
        "new_search", "more_like", "refine", "feedback",
        "explore_channel", "save", "export", "clarify", "quit"
    ]

    # For new_search / clarify
    search_goal: str | None = None

    # For more_like / feedback / save — which videos referenced
    video_numbers: list[int] = []

    # For feedback — sentiment per video
    liked: list[int] = []
    disliked: list[int] = []

    # For refine — what to change
    refinement: str | None = None
    filters: dict = {}  # {"max_duration": 300, "max_views": 10000}

    # For explore_channel
    channel_name: str | None = None

    # For compound intents — secondary action
    also: ParsedIntent | None = None

    # Agent's natural language response to the user
    response_text: str = ""
```

### The Conversation Prompt

One LLM call handles EVERYTHING: understanding, intent classification, parameter extraction, AND generating a natural response.

```python
CONVERSATION_SYSTEM = """You are a YouTube video curator having a conversation with a user.
You help them find, evaluate, and save videos.

You have access to the current search results (shown below). When the user
references videos by number (#1, #2, etc.) or by description ("the tiger one"),
resolve them to the correct video number.

For EVERY user message, you must:
1. Understand what they want (intent)
2. Extract any video numbers, filters, or search terms
3. Generate a brief, natural response

You can handle COMPOUND intents — "save #2 and find more like it" is both
SAVE and MORE_LIKE in one message."""

CONVERSATION_PROMPT = """Current results shown to user:
{current_results}

User's watchlist: {watchlist_summary}
Session preferences: {session_preferences}
Conversation so far: {recent_history}

User says: "{user_input}"

Respond with the structured ParsedIntent output."""
```

### How It Works in Practice

```
User: "that second one was amazing, save it and find more like it"

LLM returns:
{
  "intent": "more_like",
  "video_numbers": [2],
  "liked": [2],
  "also": {
    "intent": "save",
    "video_numbers": [2]
  },
  "response_text": "Saved #2! Great taste — searching for more amateur wildlife encounters like Saurabh Rajput's footage..."
}

Agent executes:
1. Save #2 to watchlist
2. Record positive feedback for #2
3. Run "more like #2" search
4. Display response_text + new results
```

### Conversation Context Window

The LLM sees:
- Current displayed results (titles + scores + channels)
- Recent conversation history (last 5-10 turns)
- Session preferences accumulated so far
- Watchlist contents

This context is ~500-800 tokens. With Groq's free tier, this call takes <1 second and costs nothing.

### Why This Is Better Than Regex

1. **Handles ambiguity**: "nah" → understands from context that it means disliking current results
2. **Compound intents**: "save 1 and 3, skip 4, and find something completely different" → three actions in one
3. **Contextual references**: "the Saurabh Rajput one" → resolves to correct video number
4. **Natural responses**: LLM generates the agent's reply naturally, not from templates
5. **Slang and emoji**: "yo this is fire 🔥" → FEEDBACK_POSITIVE
6. **Language flexibility**: Works in any language the user types in
7. **Zero maintenance**: No regex patterns to update when new interaction types emerge

---

## File Plan

### New Files

| File | Purpose | Lines (est.) |
|------|---------|-------------|
| `src/conversation/manager.py` | ConversationManager — the brain, routes intents to handlers | ~350 |
| `src/conversation/parser.py` | LLM-powered intent parsing (Pydantic structured output via Groq) | ~120 |
| `src/conversation/prompts.py` | Conversation system prompt + context builder | ~100 |
| `src/conversation/schemas.py` | ParsedIntent, ConversationState, AgentResponse Pydantic models | ~80 |
| `src/conversation/watchlist.py` | Save/export functionality | ~80 |
| `src/conversation/display.py` | Rich CLI formatting (colors, panels) | ~150 |
| `src/conversation/__init__.py` | Package exports | ~10 |

### Modified Files

| File | Change | Lines (est.) |
|------|--------|-------------|
| `main.py` | Replace one-shot with conversation loop | ~80 rewrite |
| `src/agent.py` | Add `run_mini_search()` for "more like" and add mid-iteration callback | ~40 |
| `src/nodes/filter.py` | Add `refilter_candidates()` for refinement | ~30 |
| `src/tools/youtube_search.py` | Add `search_by_channel()` method | ~30 |
| `requirements.txt` | Add `rich>=13.0` | ~1 |

### Total Estimated Code

| Category | Lines |
|----------|-------|
| New code | ~890 |
| Modified code | ~180 |
| **Total** | **~1070** |

---

## Implementation Order

```
Phase 1: Core Conversation Loop (must-have)
├── schemas.py (ParsedIntent, ConversationState, AgentResponse)
├── prompts.py (conversation system prompt + context builder)
├── parser.py (LLM-powered intent parsing via Groq structured output)
├── manager.py (conversation state + intent routing)
├── main.py (rewrite to conversation loop)
└── Test: can carry a basic back-and-forth conversation

Phase 2: Progressive Results (biggest UX win)
├── agent.py (add mid-iteration callback for progressive display)
├── display.py (Rich CLI formatted result cards with colors)
└── Test: results shown during search, user can stop early

Phase 3: "More Like This" + Refine (killer features)
├── manager.py (_handle_more_like, _handle_refine)
├── agent.py (add run_mini_search for targeted follow-up)
├── filter.py (add refilter_candidates for constraint refinement)
└── Test: "more like #2" returns targeted results

Phase 4: Feedback + Channel Explore (engagement)
├── manager.py (_handle_feedback, _handle_explore_channel)
├── youtube_search.py (add search_by_channel)
└── Test: "love #1" updates preferences, "explore channel" works

Phase 5: Save/Export + Polish (utility)
├── watchlist.py (save, remove, export as markdown/URLs)
├── display.py (Rich terminal polish — panels, tables, progress)
└── Test: full conversational flow end-to-end
```

---

## What Changes for the User

### Before (Current)

```
$ python main.py
What are you looking for? > raw India wildlife footage
Searching... [60 second silence]
[wall of 10 results in plain text]
$                                    ← conversation over
```

### After (Conversational)

```
$ python main.py
┌──────────────────────────────────────────────────────┐
│  YouTube Search Agent — Your personal video curator   │
└──────────────────────────────────────────────────────┘

You: wildlife in India

Agent: Quick question — any specific animal, or all wildlife?

You: tigers, raw footage

Agent: Searching for raw tiger footage from India...
       Found 35 candidates. Top 3:

       #1  Epic Tiger Footage! ⭐ 8.2  Abhinandan Sharma · 2.1K views
       #2  Striped Hyena Encounter ⭐ 8.1  Saurabh Rajput · 142 views
       #3  Kaziranga Field Test ⭐ 8.1  Aparupa Dey · 297K views

       Keep searching? (Enter=yes, 'done', or give feedback)

You: more like #2

Agent: Found 4 similar hidden gems...
       #4  Night Wolf Encounter ⭐ 8.4  ForestWalker · 89 views
       #5  Leopard at Dusk ⭐ 8.0  Jungle Tales · 234 views

You: save #2 #4 #5. explore ForestWalker

Agent: Saved 3 to watchlist! ✓  Exploring ForestWalker channel...
       #6  Midnight Jungle Walk ⭐ 8.1  ForestWalker · 156 views
       #7  Wild Elephant Herd ⭐ 7.6  ForestWalker · 342 views

You: save #6. now find me hidden waterfalls in India

Agent: Saved! Watchlist: 4 videos.
       Switching to hidden waterfalls...
       (Keeping your preference: amateur, raw, no commentary)
       ...

You: export

Agent: Your Watchlist (4 videos):
       1. Striped Hyena Encounter — https://youtube.com/watch?v=...
       2. Night Wolf Encounter — https://youtube.com/watch?v=...
       3. Leopard at Dusk — https://youtube.com/watch?v=...
       4. Midnight Jungle Walk — https://youtube.com/watch?v=...

       Copied to clipboard! ✓

You: done

Agent: Session saved. Found 4 gems for your watchlist.
       Your preferences have been updated for next time.
       See you! 👋
```

---

## Why This Makes It "Really Good for Humans"

| What Changes | Why It Matters |
|-------------|---------------|
| **Conversation, not query** | Humans think in dialogue, not search operators |
| **Progressive results** | No 60-second anxiety — see results as they're found |
| **"More like this"** | The most natural way to refine — point at what you like |
| **Refine from existing** | Often FREE — no API call, instant results |
| **Feedback trains it** | Agent gets smarter within the session AND across sessions |
| **Channel exploration** | Enables discovery rabbit holes — how humans actually find content |
| **Watchlist** | Something to take away — not just ephemeral text |
| **Style carries over** | "Now search waterfalls" keeps the "amateur, raw" preference |
| **No jargon** | No "strategy switching", no "5-axis rubric" — just results and conversation |

---

## Cost Analysis

| Interaction | LLM Calls | YouTube API | Free? |
|------------|-----------|-------------|-------|
| New search (4 iterations) | 12 | 20-40 | LLM free (Groq), API has daily limit |
| "More like #2" (from knowledge) | 0 | 0 | Completely free |
| "More like #2" (needs search) | 3 | 5-10 | LLM free |
| Refine (from existing) | 0 | 0 | Completely free |
| Feedback | 0 | 0 | Completely free |
| Explore channel | 0 | 1 | API only |
| Save/Export | 0 | 0 | Completely free |

**Most interactions after the initial search are FREE.** The conversation loop doesn't cost money — it re-uses existing data intelligently.

---

## Migration to Web UI (Future)

The ConversationManager is UI-agnostic. It takes text input, returns structured responses.

```python
# CLI (current)
response = manager.process_input(user_text)
display_cli(response)

# Streamlit (future)
response = manager.process_input(st.session_state.user_input)
display_streamlit(response)

# API endpoint (future)
@app.post("/chat")
def chat(request: ChatRequest):
    response = manager.process_input(request.text)
    return response.to_dict()
```

Same brain, different face. Build the CLI version now, add web UI later with zero logic changes.