from functools import lru_cache # lru_cache is a decorator that is used to cache the results of a function.
from pydantic_settings import BaseSettings,SettingsConfigDict # BaseSettings is a class that is used to store the settings of a function.
from pathlib import Path
from typing import Literal

from pydantic import SecretStr

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    APP_NAME: str = "Agentic AI Sales Automation"
    APP_VERSION: str = "0.1.0"
    
    CORS_ORIGINS: list[str] = [
    "http://localhost:5173",
    "http://127.0.0.1:5173"
]
    ENVIRONMENT: Literal[
        "development",
        "testing",
        "production"
    ] = "development"

    DEBUG: bool = False 
    ENABLE_DEV_ORG: bool = False
    DEV_ORGANIZATION_ID: str | None = None
  # Database configuration
    MONGODB_URL: SecretStr
    MONGODB_DB_NAME: str = "sales_automation"

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True
    )

@lru_cache
def get_settings() -> Settings:
    return Settings()
