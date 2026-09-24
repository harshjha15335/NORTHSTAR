from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///./trading.db"
    enable_live_trading: bool = False
    llm_provider: str = "mock"
    xai_api_key: str = ""
    xai_base_url: str = "https://api.x.ai/v1"
    xai_model: str = "grok-4.7"
    xai_timeout_seconds: float = 30.0
    xai_max_retries: int = 3
    xai_max_evidence_chars: int = 100000
    data_mode: Literal["mock", "live"] = "mock"
    twelve_data_api_key: str = ""
    twelve_data_base_url: str = "https://api.twelvedata.com"
    news_api_key: str = ""
    news_api_base_url: str = "https://newsapi.org/v2"
    provider_timeout_seconds: float = 10.0
    market_cache_ttl_seconds: int = 30
    history_cache_ttl_seconds: int = 3600
    research_cache_ttl_seconds: int = 900
    cors_origins: str = "http://localhost:5174,http://127.0.0.1:5174"
    model_config = SettingsConfigDict(
        env_file=(
            str(__import__("pathlib").Path(__file__).resolve().parents[1] / ".env"),
            "backend/.env",
            "../.env",
            ".env",
        ),
        extra="ignore",
    )


settings = Settings()
