from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_secret: SecretStr = SecretStr("")
    app_timezone: str = "Asia/Shanghai"
    database_url: str = "sqlite:///data/radar.db"
    queue_mode: Literal["local", "celery", "manual"] = "local"
    redis_url: str = "redis://127.0.0.1:6379/0"
    llm_enabled: bool = False
    compact_report: bool = False
    llm_base_url: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = ""
    news_summary_enabled: bool = False
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_api_key: SecretStr = SecretStr("")
    deepseek_model: str = "deepseek-flash"
    deepseek_timeout_seconds: int = Field(20, ge=5, le=60)
    embedding_model: str = "local-e5"
    embedding_base_url: str = ""
    embedding_api_key: SecretStr = SecretStr("")
    embedding_dim: int = Field(384, ge=1, le=4096)
    allow_remote_embedding: bool = False
    github_token: SecretStr = SecretStr("")
    search_api_key: SecretStr = SecretStr("")
    agent_seconds: int = Field(180, ge=5, le=600)
    agent_calls: int = Field(12, ge=1, le=30)
    agent_rounds: int = Field(3, ge=0, le=6)

    @property
    def ready(self):
        return bool(
            self.llm_enabled
            and self.llm_model
            and self.llm_base_url
            and self.llm_credential
        )

    @property
    def llm_credential(self):
        configured = self.llm_api_key.get_secret_value()
        if configured:
            return configured
        if urlsplit(self.llm_base_url).hostname == "api.deepseek.com":
            return self.deepseek_api_key.get_secret_value()
        return ""

    @property
    def deepseek_summary_ready(self):
        return bool(
            self.news_summary_enabled
            and self.deepseek_base_url
            and self.deepseek_model
            and self.deepseek_api_key.get_secret_value()
        )


cfg = Settings()
Path("data").mkdir(exist_ok=True)
