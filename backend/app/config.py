"""Application configuration."""

from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "Devio"

    # ── Anthropic / Claude ──
    anthropic_api_key: str = ""
    claude_chat_model: str = "claude-sonnet-4-20250514"
    claude_report_model: str = "claude-opus-4-0-20250514"

    # ── Azure OpenAI ──
    azure_openai_api_key: str = ""
    azure_openai_endpoint: str = ""
    azure_openai_api_version: str = "2024-12-01-preview"
    azure_openai_deployment: str = "gpt-4o-mini"

    # ── Shared ──
    default_model: str = "azure-gpt5.3"

    # ── Paths ──
    base_dir: Path = Path(__file__).resolve().parent.parent
    data_dir: Path = base_dir / "data"
    examples_dir: Path = data_dir / "examples"
    template_dir: Path = data_dir / "template"
    sop_dir: Path = data_dir / "sop"
    rubrics_dir: Path = data_dir / "rubrics"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
