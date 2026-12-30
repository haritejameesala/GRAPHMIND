from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "GraphMind API"
    app_env: str = "local"
    log_level: str = "INFO"
    database_url: str | None = None
    api_auth_token: str | None = None
    embedding_model: str = "BAAI/bge-base-en-v1.5"
    embedding_cache_path: str = "/models"
    llm_model: str | None = None
    llm_fallback_model: str | None = None
    llm_request_timeout_seconds: int = Field(default=45, ge=5, le=180)
    llm_max_tokens: int = 1200
    cors_origins: str = "http://localhost:3001"
    neo4j_uri: str | None = None
    neo4j_username: str = "neo4j"
    neo4j_password: str | None = None
    neo4j_database: str = "neo4j"
    graph_extraction_model: str | None = None
    graph_worker_poll_seconds: int = Field(default=5, ge=1, le=60)
    graph_max_hops: int = Field(default=2, ge=1, le=3)

    model_config = SettingsConfigDict(
        env_file=None,
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()
