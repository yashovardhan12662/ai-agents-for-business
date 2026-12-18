from functools import lru_cache
import os
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    APP_NAME: str = "RESQGRID AI"
    APP_ENV: str = "development"
    DEBUG: bool = True
    LOG_LEVEL: str = "INFO"
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # Security & Auth
    JWT_SECRET: str = "resqgrid-dev-secret-change-in-production-64bytes-minimum-key-123456"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480
    MCP_AUTH_TOKEN: str = "resqgrid-mcp-dev-token-change-in-production"
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 240

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./resqgrid_local.db"
    SYNC_DATABASE_URL: str = "sqlite:///./resqgrid_local.db"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"
    USE_REDIS: bool = False

    # AI / LLM Providers
    LLM_PROVIDER: str = "gemini"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "gpt-4o-mini"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.1"

    # External Adapters
    USE_EXTERNAL_WEATHER_API: bool = False
    OPEN_METEO_BASE_URL: str = "https://api.open-meteo.com/v1"
    USE_EXTERNAL_ROUTING_API: bool = False
    OSRM_BASE_URL: str = "https://router.project-osrm.org"
    USE_EXTERNAL_OSM_API: bool = False
    OSM_OVERPASS_URL: str = "https://overpass-api.de/api/interpreter"
    NOTIFICATION_PROVIDER: str = "console"
    NOTIFICATION_WEBHOOK_URL: str = ""

    # Operational Guardrails
    AUTO_APPROVE_MAX_COST_INR: float = 0.0
    APPROVAL_RESERVATION_THRESHOLD_UNITS: int = 250
    EXTERNAL_API_TIMEOUT_SECONDS: float = 8.0
    EXTERNAL_API_MAX_RETRIES: int = 2

    # Simulation
    ENABLE_HYDERABAD_DEMO_SEED: bool = True
    SIMULATION_TICK_SECONDS: int = 5
    LANGGRAPH_CHECKPOINT_DB: str = "./resqgrid_checkpoints.db"

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_postgres(self) -> bool:
        return self.DATABASE_URL.startswith("postgresql")

    def model_post_init(self, __context) -> None:
        # Support Vercel Marketplace Postgres env vars (POSTGRES_URL / postgres://)
        postgres_url = os.getenv("POSTGRES_URL")
        if self.DATABASE_URL == "sqlite+aiosqlite:///./resqgrid_local.db" and postgres_url:
            self.DATABASE_URL = postgres_url
        if self.DATABASE_URL.startswith("postgres://"):
            self.DATABASE_URL = "postgresql+psycopg://" + self.DATABASE_URL[len("postgres://") :]
        elif self.DATABASE_URL.startswith("postgresql://"):
            self.DATABASE_URL = "postgresql+psycopg://" + self.DATABASE_URL[len("postgresql://") :]

        if self.SYNC_DATABASE_URL == "sqlite:///./resqgrid_local.db":
            if self.DATABASE_URL.startswith("postgresql+asyncpg://"):
                self.SYNC_DATABASE_URL = "postgresql+psycopg://" + self.DATABASE_URL[len("postgresql+asyncpg://") :]
            elif self.DATABASE_URL.startswith("postgresql"):
                self.SYNC_DATABASE_URL = self.DATABASE_URL

        # Vercel Functions mount /var/task read-only; only /tmp is writable at runtime
        if os.getenv("VERCEL"):
            if self.DATABASE_URL.startswith("sqlite") and "./resqgrid_local.db" in self.DATABASE_URL:
                self.DATABASE_URL = "sqlite+aiosqlite:////tmp/resqgrid_local.db"
            if self.SYNC_DATABASE_URL.startswith("sqlite") and "./resqgrid_local.db" in self.SYNC_DATABASE_URL:
                self.SYNC_DATABASE_URL = "sqlite:////tmp/resqgrid_local.db"
            if self.LANGGRAPH_CHECKPOINT_DB == "./resqgrid_checkpoints.db":
                self.LANGGRAPH_CHECKPOINT_DB = "/tmp/resqgrid_checkpoints.db"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
