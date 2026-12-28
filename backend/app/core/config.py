from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "GraphMind API"
    app_env: str = "local"
    log_level: str = "INFO"
    database_url: str | None = None
    embedding_model: str = "BAAI/bge-base-en-v1.5"
    embedding_cache_path: str = "/models"
    llm_model: str | None = None
    llm_max_tokens: int = 1200

    model_config = SettingsConfigDict(
        env_file=None,
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()
