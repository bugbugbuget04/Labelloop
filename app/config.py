from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Each field is filled from an environment variable of the same name
    # (or from the .env file). No default for database_url: if it's missing,
    # the app should refuse to start rather than guess.
    database_url: str
    labeler: Literal["mock", "claude"] = "mock"  # anything else: refuse to start

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
