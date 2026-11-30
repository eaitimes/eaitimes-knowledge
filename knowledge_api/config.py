from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    knowledge_db_url: SecretStr
    knowledge_redis_url: SecretStr = SecretStr("redis://127.0.0.1:6379/0")
    knowledge_artifact_dir: Path = Path("artifacts")
    knowledge_admin_token: SecretStr = SecretStr("")
    knowledge_global_daily_limit: int = Field(default=10_000, ge=1)
    knowledge_global_concurrency_limit: int = Field(default=20, ge=1)
    knowledge_cli_public_url: str = ""
    knowledge_cli_lark_consumers: dict[str, str] = Field(default_factory=dict)
    lark_app_id: str = ""
    lark_app_secret: SecretStr = SecretStr("")
    lark_api_base_url: str = "https://open.feishu.cn/open-apis"
    lark_accounts_base_url: str = "https://accounts.feishu.cn"

    @field_validator("knowledge_db_url")
    @classmethod
    def validate_db_driver(cls, value: SecretStr) -> SecretStr:
        try:
            url = make_url(value.get_secret_value())
        except ArgumentError:
            raise ValueError("Use an async MySQL or SQLite SQLAlchemy URL") from None
        if url.drivername not in {"mysql+aiomysql", "sqlite+aiosqlite"}:
            raise ValueError("Use an async MySQL or SQLite SQLAlchemy URL")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()


SettingsDep = Annotated[Settings, Depends(get_settings)]
