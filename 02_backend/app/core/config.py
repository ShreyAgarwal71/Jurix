from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    clerk_jwt_key: str | None = None
    # Clerk's secret API key, which only account deletion uses: DELETE /users/me removes the
    # Clerk user with it (app/services/account_deletion.py). Keep it in .env only; SecretStr
    # keeps it out of repr(settings). Without it that route answers 503 and deletes nothing.
    clerk_secret_key: SecretStr = SecretStr("")

    database_url: str = "postgresql+psycopg://jurix:jurix@localhost:5432/jurix"
    # Only needed for case-law ingestion (app/ingestion/case_law).
    courtlistener_api_token: str = ""

    # Purdue GenAI, the model behind app/ai/purdue_genai.py. The key is personal: create it in
    # GenAI Studio (avatar > Settings > Account > API keys) and keep it in .env only; SecretStr
    # keeps it out of repr(settings). The model is the id of one the key may use (GET
    # {genai_base_url}/models lists them); no default, so every laptop sets it on purpose.
    genai_api_key: SecretStr = SecretStr("")
    genai_model: str = ""
    genai_structured_backend: Literal["vllm", "ollama"] = "vllm"
    genai_base_url: str = "https://genai.rcac.purdue.edu/api"

    # Local testing only (US-02-B, T-79): accounts with these emails, separated by commas, are
    # shown the first-login walkthrough on every visit. Leave it empty anywhere but a laptop.
    walkthrough_test_emails: str = ""


settings = Settings()
