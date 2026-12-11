from functools import lru_cache
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    bot_token: str = ""
    admin_ids: Annotated[list[int], NoDecode] = []
    admin_usernames: Annotated[list[str], NoDecode] = []
    channel_username: str = "@qubit_10"
    support_username: str = "@qubit_support"
    db_url: str = "sqlite+aiosqlite:///data/qmarket.db"
    timezone: str = "Asia/Tehran"
    proxy_url: str = ""

    @field_validator("admin_ids", mode="before")
    @classmethod
    def _split_ids(cls, v):
        if isinstance(v, int):
            return [v]
        if isinstance(v, str):
            return [int(x) for x in v.replace(" ", "").split(",") if x]
        return v

    @field_validator("admin_usernames", mode="before")
    @classmethod
    def _split_usernames(cls, v):
        if isinstance(v, str):
            return [x.lstrip("@").lower() for x in v.replace(" ", "").split(",") if x]
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
