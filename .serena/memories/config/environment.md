# Environment & Configuration

## .env Variables
```
# Required
YOUTUBE_API_KEY=          # Google Cloud Console → YouTube Data API v3
GROQ_API_KEY=             # console.groq.com → API Keys

# LLM
LLM_MODEL=llama-3.3-70b-versatile

# Agent
MAX_ITERATIONS=4
MAX_RESULTS_PER_QUERY=10

# Knowledge Layer
ENABLE_KNOWLEDGE_LAYER=true
ENABLE_EMBEDDINGS=true
ENABLE_KNOWLEDGE_GRAPH=true
KNOWLEDGE_DB_PATH=knowledge.db
KNOWLEDGE_GRAPH_PATH=knowledge_graph.json
EMBEDDING_MODEL=all-MiniLM-L6-v2

# LangSmith (optional)
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=        # smith.langchain.com → API Keys
LANGCHAIN_PROJECT=youtube-search-agent
```

## Config Class (src/config.py)
- Pydantic BaseSettings with `extra="ignore"` (allows LangSmith env vars)
- Loads from .env via python-dotenv
- All knowledge layer settings have defaults and are toggleable

## Dependencies (requirements.txt)
```
langgraph>=0.4
langchain-core>=0.3
langchain-groq>=0.2
google-api-python-client>=2.100
youtube-transcript-api>=1.0
pydantic>=2.0
pydantic-settings>=2.0
python-dotenv>=1.0
tenacity>=8.0
structlog>=24.0
sentence-transformers>=3.0
networkx>=3.0
numpy>=1.24
```

## Running
```bash
source .venv/bin/activate
python main.py                                    # Interactive mode
python main.py "raw India wildlife expedition"    # Direct query
```
