from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = ""
    JWT_SECRET: str = "dev-secret-change-in-production-min-32-bytes"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days

    GROQ_API_KEY: str = ""
    GEMINI_API_KEY: str = ""

    ADMIN_EMAIL: str = "admin@krikbuzz.live"
    ADMIN_PASSWORD: str = "AdminPass123!"
    FAN_EMAIL: str = "fan@krikbuzz.live"
    FAN_PASSWORD: str = "FanPass123!"

    DEMO_BALL_INTERVAL_SECONDS: float = 3.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
