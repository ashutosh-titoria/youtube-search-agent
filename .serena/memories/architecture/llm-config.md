# LLM Configuration

## Current: Groq / Llama 3.3 70B Versatile (FREE)
- Package: `langchain-groq` (ChatGroq)
- Model: `llama-3.3-70b-versatile`
- Key: `GROQ_API_KEY` in .env (from console.groq.com)
- Cost: $0 (free tier)
- Structured output: via `.with_structured_output(PydanticModel)` — works but sometimes skips optional fields like `reasoning`
- Token limits: evaluator batch reduced to 15 candidates to fit output budget
- All 4 LLM nodes use identical pattern:
  ```python
  llm = ChatGroq(model=settings.llm_model, api_key=settings.groq_api_key).with_structured_output(Model)
  result = llm.invoke([{"role": "system", ...}, {"role": "user", ...}])
  ```

## LLM History (tried and switched)
1. **Anthropic Claude** (langchain-anthropic) — original, user wanted free
2. **OpenAI GPT-4o** (langchain-openai) — worked well, user wanted free
3. **Google Gemini 2.0 Flash** (langchain-google-genai) — free tier blocked in India (limit: 0)
4. **Groq Llama 3.3 70B** (langchain-groq) — current, free, works, no region restrictions

## Key Groq Quirks
- VideoScore.reasoning field had to be made optional (`default=""`) because Llama skips it
- Evaluator max candidates reduced from 25 to 15 to avoid output truncation
- Structured output works via tool calling, not native JSON mode
- Rate limits: 30 RPM, but parallel fan-out of 5-8 search queries is fine since those are YouTube API calls not LLM calls

## Config (src/config.py)
```python
groq_api_key: str
llm_model: str = "llama-3.3-70b-versatile"
```
