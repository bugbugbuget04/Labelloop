from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Each field is filled from an environment variable of the same name
    # (or from the .env file). No default for database_url: if it's missing,
    # the app should refuse to start rather than guess.
    database_url: str
    labeler: Literal["mock", "claude"] = "mock"  # anything else: refuse to start
    # Only used when LABELER=claude. SPEC section 7 asks for a small, cheap model.
    anthropic_api_key: str | None = None
    claude_model: str = "claude-haiku-5-5"
    # Which websites may call the API from a browser (the React app). Comma-separated.
    allowed_origins: str = "http://localhost:5173"
    # Login cookie. Secure = only sent over HTTPS. Browsers still accept it on
    # http://localhost, so leave this True unless your browser refuses to log you in locally.
    cookie_secure: bool = True
    session_days: int = 7

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
