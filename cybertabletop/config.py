from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore", env_ignore_empty=True, hide_input_in_errors=True)
    database_url: str = f"sqlite:///{(ROOT / 'runtime/demo.db').as_posix()}"
    jwt_secret: str = ""
    admin_password: str = ""
    llm_mode: Literal["demo", "auto", "groq", "ollama"] = "demo"
    groq_api_key: str = Field(default="", repr=False)
    groq_model: str = "openai/gpt-oss-20b"
    ollama_model: str = "llama3.2:3b"
    ollama_url: str = "http://127.0.0.1:11434"
    llm_timeout: float = Field(default=90, gt=0, le=600)
    groq_input_usd_per_million: float | None = None
    groq_output_usd_per_million: float | None = None


settings = Settings()
