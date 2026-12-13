from functools import lru_cache
from typing import Annotated

from pydantic import field_validator, model_validator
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

    @model_validator(mode="before")
    @classmethod
    def _route_non_numeric_admin_ids(cls, data):
        if not isinstance(data, dict):
            return data
        raw_ids = data.get("admin_ids")
        if isinstance(raw_ids, str):
            nums: list[str] = []
            extra_unames: list[str] = []
            for part in raw_ids.replace(" ", "").split(","):
                if not part:
                    continue
                if part.lstrip("-").isdigit():
                    nums.append(part)
                else:
                    extra_unames.append(part.lstrip("@").lower())
            data = dict(data)
            data["admin_ids"] = ",".join(nums)
            if extra_unames:
                existing = data.get("admin_usernames", "")
                if isinstance(existing, list):
                    data["admin_usernames"] = existing + extra_unames
                else:
                    merged = [x for x in str(existing).split(",") if x.strip()] + extra_unames
                    data["admin_usernames"] = ",".join(merged)
        return data

    @field_validator("admin_ids", mode="before")
    @classmethod
    def _split_ids(cls, v):
        if isinstance(v, int):
            return [v]
        if isinstance(v, str):
            return [int(x) for x in v.replace(" ", "").split(",") if x.lstrip("-").isdigit()]
        return v

    @field_validator("admin_usernames", mode="before")
    @classmethod
    def _split_usernames(cls, v):
        if isinstance(v, str):
            return list(dict.fromkeys(x.lstrip("@").lower() for x in v.replace(" ", "").split(",") if x))
        if isinstance(v, list):
            return list(dict.fromkeys(str(x).lstrip("@").lower() for x in v if str(x).strip()))
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
