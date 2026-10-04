from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    clerk_jwt_key: str | None = None

    database_url: str = "postgresql+psycopg://jurix:jurix@localhost:5432/jurix"
    # Only needed for case-law ingestion (app/ingestion/case_law).
    courtlistener_api_token: str = ""


settings = Settings()
