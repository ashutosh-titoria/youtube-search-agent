# Conversational Agent Plan (Phase 3 — Next to Build)

## Core Principle
Stop being a search tool. Start being a curator you can TALK to.

## Key Design: LLM-Powered Intent (NOT Static Regex)
Since we have free Groq/Llama, use it for ALL intent classification:
- ParsedIntent Pydantic model via .with_structured_output()
- Handles compound intents: "save #2 and find more like it" → SAVE + MORE_LIKE
- Resolves contextual references: "the Saurabh Rajput one" → #2
- Understands slang: "yo this is fire" → FEEDBACK_POSITIVE
- One LLM call (~500 tokens, <1s) handles intent + parameter extraction + natural response

## Intents
new_search, more_like, refine, feedback, explore_channel, save, export, clarify, quit

## New Files (7)
- src/conversation/manager.py — ConversationManager (state + routing) ~350 lines
- src/conversation/parser.py — LLM intent parser via Groq ~120 lines
- src/conversation/prompts.py — Conversation system prompt + context builder ~100 lines
- src/conversation/schemas.py — ParsedIntent, ConversationState, AgentResponse ~80 lines
- src/conversation/watchlist.py — Save/export ~80 lines
- src/conversation/display.py — Rich CLI formatting ~150 lines
- src/conversation/__init__.py

## Modified Files
- main.py — rewrite to conversation loop
- src/agent.py — add run_mini_search(), mid-iteration callback
- src/nodes/filter.py — add refilter_candidates()
- src/tools/youtube_search.py — add search_by_channel()
- requirements.txt — add rich>=13.0

## 5 Implementation Phases
1. Core conversation loop (intent + routing + state)
2. Progressive results (mid-search display + early stop)
3. "More like this" + Refine (killer features, often FREE)
4. Feedback + channel explore (engagement)
5. Watchlist + Rich CLI polish

## Key Insight
Most interactions AFTER the initial search cost ZERO — re-filter existing candidates or search knowledge base. Conversation doesn't burn API calls.

## Full plan: claudedocs/conversational-agent-plan.md
