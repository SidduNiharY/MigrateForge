"""Multi-provider LLM routing and availability schemas.

Raw API keys are NEVER included in any response schema.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ProviderName = Literal["ollama", "anthropic", "openai", "openai_compatible"]
ModelTier = Literal["fast", "coding"]
PromptCachingMode = Literal[
    "ollama_kv_prefix",
    "anthropic_ephemeral_cache",
    "openai_auto_prefix_cache",
    "prefix_reuse",
]


class ProviderRoutingConfig(BaseModel):
    """Per-run hybrid Fast + Coding provider selection and budget/privacy controls."""

    fast_provider: ProviderName = Field(
        default="ollama",
        description="Provider used for fast classification, contextualization, and CRAG grading.",
    )
    fast_model: str = Field(
        default="qwen2.5:7b",
        description="Model identifier for the fast tier.",
    )
    coding_provider: ProviderName = Field(
        default="ollama",
        description="Provider used for multi-file code generation and migration synthesis.",
    )
    coding_model: str = Field(
        default="qwen2.5-coder:14b",
        description="Model identifier for the coding/reasoning tier.",
    )
    max_run_budget_usd: float | None = Field(
        default=5.0,
        ge=0.0,
        description="Optional USD spend cap for this migration run (None = unlimited).",
    )
    allow_cloud_override_on_restricted: bool = Field(
        default=False,
        description=(
            "Explicit override allowing cloud providers on restricted clearance runs. "
            "Defaults to False (automatic local Ollama fallback)."
        ),
    )


class ModelPricing(BaseModel):
    """Token pricing per 1 million tokens in USD."""

    input_per_1m_usd: float = Field(ge=0.0)
    output_per_1m_usd: float = Field(ge=0.0)
    cached_input_per_1m_usd: float = Field(default=0.0, ge=0.0)


class ProviderAvailability(BaseModel):
    """Public capability metadata for a configured LLM provider (never exposes secrets)."""

    provider: ProviderName
    display_name: str
    configured: bool = Field(
        description="True when server-side credentials or local endpoint are configured."
    )
    is_local: bool = Field(
        description="True for local Ollama (zero egress, $0.00 cost)."
    )
    models: list[str] = Field(default_factory=list)
    default_fast_model: str
    default_coding_model: str
    prompt_caching_mode: PromptCachingMode
    pricing_per_1m_tokens: dict[str, ModelPricing] = Field(default_factory=dict)
    notes: str = ""


class ProvidersResponse(BaseModel):
    """Response payload for GET /api/providers."""

    providers: list[ProviderAvailability]
    default_routing: ProviderRoutingConfig
    embeddings_model: str = "nomic-embed-text"
    embeddings_dimensions: int = 768
    ollama_profile: Literal["default", "standard", "lite"] = "standard"
    restricted_clearance_blocks_cloud_by_default: bool = True
