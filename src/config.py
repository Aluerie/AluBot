# Copyright (C) 2020-present, Irene Adler 💜 (@Aluerie).
# Licensed under MPL-2.0, see the LICENSE file for details.
"""Config."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict

__all__ = ("env",)


class EnvConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_ignore_empty=True,
        extra="ignore",
    )


class Env(EnvConfig):
    PROJECT_NAME: str
    DISCORD_TOKEN_ALUBOT: str
    DISCORD_TOKEN_YENBOT: str
    DATABASE_URL: str  # on the VPS, the systemd unit sets it, overriding .env
    WEBHOOK_DOTANEWS: str
    WEBHOOK_ERRORS: str
    WEBHOOK_NOTIFICATIONS: str
    WEBHOOK_SPAM: str
    PING_PROD_MENTION: str
    PING_TEST_MENTION: str
    WOLFRAM_TOKEN: str
    GIT_PERSONAL_TOKEN: str
    LOCAL_API_KEY: str
    HEALTHCHECK_URL: str = ""


env = Env()
