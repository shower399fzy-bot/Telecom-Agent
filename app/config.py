from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "telecom-agent"
    app_env: Literal["development", "test", "production"] = "development"

    model_api_key: SecretStr = SecretStr("")
    model_base_url: str = "https://api.openai.com/v1"
    model_name: str = ""

    mysql_host: str = "127.0.0.1"
    mysql_port: int = Field(default=3306, ge=1, le=65535)
    mysql_user: str = "telecom"
    mysql_password: SecretStr = SecretStr("")
    mysql_database: str 
    mysql_database_mock: str
    telecom_api_base_url: str





@lru_cache
def get_settings() -> Settings:
    return Settings()
