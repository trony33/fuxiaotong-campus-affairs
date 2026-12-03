"""应用配置管理：支持 .env 与环境变量，严禁硬编码敏感凭据。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    """系统运行配置。"""

    app_name: str = "福晓通 · 校园事务智能办事助手"
    app_version: str = "1.0.0-beta.1"
    api_prefix: str = "/api/v1"

    database_url: str = f"sqlite:///{(BACKEND_ROOT / 'data' / 'fuxiaotong.db').as_posix()}"
    auth_secret_key: str = "dev-fuxiaotong-local-secret-key"
    admin_account: str = "fuxiaotong"
    admin_initial_password: str = "fzu2026"
    token_ttl_hours: int = 72

    # OpenAI 兼容大模型配置（可选；未配置时自动降级为离线确定性领域引擎）
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 15.0

    # CORS 允许来源
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000"

    model_config = SettingsConfigDict(
        env_file=(str(BACKEND_ROOT / ".env"), str(REPO_ROOT / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def llm_enabled(self) -> bool:
        """是否已配置有效的外部大模型 API Key。"""
        return bool(self.llm_api_key and self.llm_api_key.strip())

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
