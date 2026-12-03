"""应用配置：全部可通过环境变量覆盖（前缀 OUTSEA_），默认值面向本地演示。"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from .sealed_key import read_project_token

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
PROJECT_DIR = BASE_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="OUTSEA_",
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Outsea 客商对接智能系统"
    api_prefix: str = "/api/v1"
    environment: str = "development"
    host: str = "0.0.0.0"
    port: int = 8000

    # 数据库：默认 SQLite 文件；生产用 OUTSEA_DATABASE_URL=postgresql+psycopg://...
    database_url: str = Field(
        default_factory=lambda: f"sqlite:///{(BASE_DIR / 'outsea.db').as_posix()}"
    )

    # 鉴权：生产务必用 OUTSEA_JWT_SECRET 覆盖（>=32 字节）
    jwt_secret: str = "dev-only-change-me-0123456789abcdef"
    jwt_algorithm: str = "HS256"
    token_expire_minutes: int = 60 * 24 * 7
    cookie_name: str = "outsea_token"
    cookie_secure: bool = False
    cookie_samesite: str = "lax"

    # 前端跨域（同源部署或 Vite 代理时其实用不到，保留给直连场景）
    cors_origins: list[str] = [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ]

    # 单容器部署时由 FastAPI 托管前端构建产物
    static_dir: str = str(PROJECT_DIR / "frontend" / "dist")

    zhihu_access_secret: SecretStr | None = None
    deepseek_api_key: SecretStr | None = None
    deepseek_unlock_key: SecretStr | None = None
    deepseek_model: str = "deepseek-flash"
    factory_catalog_path: Path | None = None

    seed_on_startup: bool = True


def get_settings() -> Settings:
    settings = Settings()
    if not settings.deepseek_api_key:
        unlock = settings.deepseek_unlock_key
        token = read_project_token(unlock.get_secret_value() if unlock else None)
        if token:
            settings.deepseek_api_key = SecretStr(token)
    return settings
