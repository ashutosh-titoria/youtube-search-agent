from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    youtube_api_key: str
    groq_api_key: str
    llm_model: str = "llama-3.3-70b-versatile"
    max_iterations: int = 4
    max_results_per_query: int = 10
    max_llm_calls_per_search: int = 12
    youtube_api_budget: int = 2000

    # Knowledge layer
    knowledge_db_path: str = "knowledge.db"
    knowledge_graph_path: str = "knowledge_graph.json"
    embedding_model: str = "all-MiniLM-L6-v2"
    semantic_dedup_threshold: float = 0.85
    enable_knowledge_layer: bool = True
    enable_embeddings: bool = True
    enable_knowledge_graph: bool = True

    # Cognee backend (set USE_COGNEE=true to replace SQLite+NetworkX with Cognee)
    use_cognee: bool = False
    cognee_data_root: str = ".cognee_db"
    cognee_cognify_batch_size: int = 5


def get_settings() -> Settings:
    return Settings()
