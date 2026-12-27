"""Server-side application configuration via pydantic-settings.

Cloud LLM API keys live strictly in server-side environment / .env files
and are NEVER serialized to API responses or exposed to browser clients.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed MigrateForge backend settings."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Service metadata
    app_name: str = "MigrateForge"
    environment: Literal["development", "test", "production"] = Field(
        default="development",
        validation_alias=AliasChoices("ENVIRONMENT", "MIGRATEFORGE_ENV"),
    )
    debug: bool = False
    api_host: str = "0.0.0.0"
    api_port: int = Field(default=8000, validation_alias=AliasChoices("API_PORT", "BACKEND_PORT"))
    public_base_url: str = "http://localhost:8000"
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    # Local Ollama (Zero-Key Default)
    ollama_base_url: str = "http://localhost:11434"
    ollama_profile: Literal["default", "standard", "lite"] = "standard"
    ollama_fast_model: str = "qwen2.5:7b"
    ollama_coding_model: str = "qwen2.5-coder:14b"
    ollama_lite_fast_model: str = "qwen2.5:3b"
    ollama_lite_coding_model: str = "qwen2.5-coder:7b"
    ollama_embed_model: str = Field(
        default="nomic-embed-text",
        validation_alias=AliasChoices("OLLAMA_EMBED_MODEL", "EMBEDDING_MODEL"),
    )
    ollama_keep_alive: str = "15m"
    ollama_embeddings_remote: bool = False

    # Server-Side Cloud LLM Keys (NEVER exposed to UI)
    anthropic_api_key: SecretStr | None = None
    anthropic_fast_model: str = "claude-3-5-haiku-latest"
    anthropic_coding_model: str = "claude-sonnet-4-20250514"

    openai_api_key: SecretStr | None = None
    openai_fast_model: str = "gpt-4.1-mini"
    openai_coding_model: str = "gpt-4.1"

    openai_compat_base_url: str | None = None
    openai_compat_api_key: SecretStr | None = None
    openai_compat_fast_model: str = "meta-llama/llama-3.3-70b-instruct"
    openai_compat_coding_model: str = "qwen/qwen-2.5-coder-32b-instruct"

    # Databases, Graph, Cache & Observability
    database_url: str = "sqlite+aiosqlite:///./migrateforge_local.db"
    redis_url: str = "redis://localhost:6379/0"
    falkordb_url: str | None = None
    falkordb_host: str = "localhost"
    falkordb_port: int = 6380
    falkordb_graph_name: str = "migrateforge"
    langfuse_host: str | None = "http://localhost:3001"
    langfuse_public_key: str | None = None
    langfuse_secret_key: SecretStr | None = None

    # MCP Services (Shared Port Map) & Live Service Defaults
    rust_mcp_url: str = "http://localhost:8081/mcp"
    knowledge_mcp_url: str = "http://localhost:8082/mcp"
    prefer_remote_mcp: bool = True
    connect_falkordb: bool = True

    # Two-Stage Polyglot Docker Sandbox Limits
    sandbox_mode: Literal["docker", "local_mock", "mock"] = "local_mock"
    sandbox_py_image: str = Field(
        default="migrateforge-sandbox:py312",
        validation_alias=AliasChoices("SANDBOX_PY_IMAGE", "SANDBOX_PY312_IMAGE"),
    )
    sandbox_node_image: str = Field(
        default="migrateforge-sandbox:node22-pw",
        validation_alias=AliasChoices("SANDBOX_NODE_IMAGE", "SANDBOX_NODE22_PW_IMAGE"),
    )
    sandbox_cpu_quota: int = 200_000  # 2 vCPUs
    sandbox_py_mem_limit: str = Field(
        default="2g",
        validation_alias=AliasChoices("SANDBOX_PY_MEM_LIMIT", "SANDBOX_MEMORY_LIMIT"),
    )
    sandbox_node_mem_limit: str = "4g"
    sandbox_pids_limit: int = 256
    sandbox_cmd_timeout_sec: int = Field(
        default=60,
        validation_alias=AliasChoices("SANDBOX_CMD_TIMEOUT_SEC", "SANDBOX_CMD_TIMEOUT_SECONDS"),
    )
    sandbox_wave_timeout_sec: int = Field(
        default=300,
        validation_alias=AliasChoices("SANDBOX_WAVE_TIMEOUT_SEC", "SANDBOX_WAVE_TIMEOUT_SECONDS"),
    )

    # Budgets & Security
    default_max_run_budget_usd: float | None = 5.0
    persona_signing_secret: SecretStr = Field(
        default=SecretStr("migrateforge-dev-persona-secret"),
        validation_alias=AliasChoices("PERSONA_SIGNING_SECRET", "MIGRATEFORGE_SECRET_KEY"),
    )
    require_signed_persona: bool = False

    # Workspace & Paths
    workspace_root: str = str(Path(__file__).resolve().parents[3])
    artifacts_dir: str = Field(
        default=str(Path(__file__).resolve().parents[2] / "artifacts"),
        validation_alias=AliasChoices("ARTIFACTS_DIR", "ARTIFACTS_ROOT"),
    )
    demo_env_dir: str = str(Path(__file__).resolve().parents[3] / "demo_env")
    skills_dir: str = str(Path(__file__).resolve().parents[3] / "skills")

    @property
    def active_ollama_fast_model(self) -> str:
        if self.ollama_profile == "lite":
            return self.ollama_lite_fast_model
        return self.ollama_fast_model

    @property
    def active_ollama_coding_model(self) -> str:
        if self.ollama_profile == "lite":
            return self.ollama_lite_coding_model
        return self.ollama_coding_model

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings singleton."""
    return Settings()
