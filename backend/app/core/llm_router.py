"""Multi-Provider LLM Router, Local-Pinned 768d Embeddings, Provider-Native CAG,
Presidio PII Scrubbing, Restricted Clearance Guard, and USD BudgetGuardMiddleware.
"""

from __future__ import annotations

import hashlib
import importlib
import math
import re
from dataclasses import dataclass, field
from typing import Any

import httpx
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

from app.core.config import Settings
from app.core.security import ClearanceLevel
from app.core.telemetry import (
    LLM_CALLS_TOTAL,
    LLM_COST_USD_TOTAL,
    LLM_TOKENS_TOTAL,
    LangfuseTracerHook,
    get_logger,
    record_security_event,
)
from app.schemas.migration import CostEntrySummary, EffectiveProviderInfo
from app.schemas.providers import (
    ModelPricing,
    ModelTier,
    PromptCachingMode,
    ProviderAvailability,
    ProviderName,
    ProviderRoutingConfig,
    ProvidersResponse,
)

# Pricing per 1M tokens in USD
MODEL_PRICING_USD: dict[str, ModelPricing] = {
    # Local Ollama — $0.00
    "qwen2.5:7b": ModelPricing(input_per_1m_usd=0.0, output_per_1m_usd=0.0, cached_input_per_1m_usd=0.0),
    "qwen2.5-coder:14b": ModelPricing(input_per_1m_usd=0.0, output_per_1m_usd=0.0, cached_input_per_1m_usd=0.0),
    "qwen2.5:3b": ModelPricing(input_per_1m_usd=0.0, output_per_1m_usd=0.0, cached_input_per_1m_usd=0.0),
    "qwen2.5-coder:7b": ModelPricing(input_per_1m_usd=0.0, output_per_1m_usd=0.0, cached_input_per_1m_usd=0.0),
    # Anthropic Claude
    "claude-3-5-haiku-latest": ModelPricing(input_per_1m_usd=0.80, output_per_1m_usd=4.00, cached_input_per_1m_usd=0.08),
    "claude-sonnet-4-20250514": ModelPricing(input_per_1m_usd=3.00, output_per_1m_usd=15.00, cached_input_per_1m_usd=0.30),
    "claude-3-7-sonnet-latest": ModelPricing(input_per_1m_usd=3.00, output_per_1m_usd=15.00, cached_input_per_1m_usd=0.30),
    # OpenAI
    "gpt-4.1-mini": ModelPricing(input_per_1m_usd=0.40, output_per_1m_usd=1.60, cached_input_per_1m_usd=0.10),
    "gpt-4.1": ModelPricing(input_per_1m_usd=2.00, output_per_1m_usd=8.00, cached_input_per_1m_usd=0.50),
    "o3-mini": ModelPricing(input_per_1m_usd=1.10, output_per_1m_usd=4.40, cached_input_per_1m_usd=0.55),
    # OpenAI-Compatible Hosted Open-Weight Defaults
    "meta-llama/llama-3.3-70b-instruct": ModelPricing(input_per_1m_usd=0.20, output_per_1m_usd=0.60, cached_input_per_1m_usd=0.10),
    "qwen/qwen-2.5-coder-32b-instruct": ModelPricing(input_per_1m_usd=0.25, output_per_1m_usd=0.75, cached_input_per_1m_usd=0.12),
}

DEFAULT_CLOUD_FALLBACK_PRICING = ModelPricing(
    input_per_1m_usd=1.00,
    output_per_1m_usd=3.00,
    cached_input_per_1m_usd=0.25,
)


def calculate_cost_usd(
    *,
    provider: ProviderName,
    model: str,
    input_tokens: int,
    output_tokens: int,
    cached_tokens: int = 0,
) -> float:
    """Compute exact USD cost for a single LLM invocation."""
    if provider == "ollama":
        return 0.0
    pricing = MODEL_PRICING_USD.get(model, DEFAULT_CLOUD_FALLBACK_PRICING)
    uncached_input = max(0, input_tokens - cached_tokens)
    cost = (
        (uncached_input / 1_000_000.0) * pricing.input_per_1m_usd
        + (cached_tokens / 1_000_000.0) * pricing.cached_input_per_1m_usd
        + (output_tokens / 1_000_000.0) * pricing.output_per_1m_usd
    )
    return round(cost, 6)


# ---------------------------------------------------------------------------
# Presidio PII Scrubber (with deterministic offline regex fallback)
# ---------------------------------------------------------------------------

_PII_REGEX_RULES: list[tuple[str, re.Pattern[str], str]] = [
    (
        "SECRET_KEY",
        re.compile(r"\b(sk-ant-[A-Za-z0-9_-]{12,}|sk-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,})\b"),
        "<SECRET_REDACTED>",
    ),
    (
        "EMAIL_ADDRESS",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "<EMAIL_REDACTED>",
    ),
    (
        "US_SSN",
        re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
        "<SSN_REDACTED>",
    ),
    (
        "CREDIT_CARD",
        re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b"),
        "<CREDIT_CARD_REDACTED>",
    ),
    (
        "PHONE_NUMBER",
        re.compile(r"(?<!\d)(?:\+1[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]\d{3}[-.\s]\d{4}(?!\d)"),
        "<PHONE_REDACTED>",
    ),
    (
        "IP_ADDRESS",
        re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\b"),
        "<IP_REDACTED>",
    ),
]


@dataclass(slots=True)
class PIIScrubResult:
    """Outcome of scrubbing outbound text before cloud LLM calls."""

    scrubbed_text: str
    redactions_count: int
    entity_types: list[str] = field(default_factory=list)
    engine: str = "regex_fallback"


class PIIScrubber:
    """Microsoft Presidio PII scrubber with automatic offline regex fallback."""

    def __init__(self, *, prefer_presidio: bool = True) -> None:
        self._analyzer: Any | None = None
        self._anonymizer: Any | None = None
        self._engine = "regex_fallback"

        if prefer_presidio:
            try:
                analyzer_mod = importlib.import_module("presidio_analyzer")
                anonymizer_mod = importlib.import_module("presidio_anonymizer")
                self._analyzer = analyzer_mod.AnalyzerEngine()
                self._anonymizer = anonymizer_mod.AnonymizerEngine()
                self._engine = "presidio"
            except Exception:
                self._analyzer = None
                self._anonymizer = None
                self._engine = "regex_fallback"

    @property
    def engine(self) -> str:
        return self._engine

    def scrub(self, text: str) -> PIIScrubResult:
        """Scrub PII and leaked credentials from outbound cloud prompt text."""
        if not text:
            return PIIScrubResult(scrubbed_text=text, redactions_count=0, engine=self._engine)

        entity_types: list[str] = []
        total_redactions = 0
        current = text

        # Always scrub secrets/API keys first (Presidio does not classify API keys by default)
        secret_name, secret_pat, secret_repl = _PII_REGEX_RULES[0]
        current, n_sec = secret_pat.subn(secret_repl, current)
        if n_sec:
            total_redactions += n_sec
            entity_types.append(secret_name)

        if self._analyzer is not None and self._anonymizer is not None:
            try:
                results = self._analyzer.analyze(text=current, language="en")
                if results:
                    anonymized = self._anonymizer.anonymize(text=current, analyzer_results=results)
                    current = anonymized.text
                    total_redactions += len(results)
                    entity_types.extend(sorted({r.entity_type for r in results}))
                    if total_redactions:
                        record_security_event("pii_scrubbed")
                    return PIIScrubResult(
                        scrubbed_text=current,
                        redactions_count=total_redactions,
                        entity_types=entity_types,
                        engine="presidio",
                    )
            except Exception:
                # Fall through cleanly to deterministic regex scrubber
                pass

        for entity_name, pattern, replacement in _PII_REGEX_RULES[1:]:
            current, n = pattern.subn(replacement, current)
            if n:
                total_redactions += n
                entity_types.append(entity_name)

        if total_redactions:
            record_security_event("pii_scrubbed")

        return PIIScrubResult(
            scrubbed_text=current,
            redactions_count=total_redactions,
            entity_types=entity_types,
            engine="regex_fallback",
        )


# ---------------------------------------------------------------------------
# BudgetGuardMiddleware
# ---------------------------------------------------------------------------


class BudgetExceededError(RuntimeError):
    """Raised when a migration run would exceed its configured USD budget cap."""

    def __init__(self, *, spent_usd: float, max_budget_usd: float, migration_id: str) -> None:
        self.spent_usd = spent_usd
        self.max_budget_usd = max_budget_usd
        self.migration_id = migration_id
        super().__init__(
            f"Run '{migration_id}' exceeded max_run_budget_usd=${max_budget_usd:.4f} "
            f"(spent=${spent_usd:.4f})."
        )


class BudgetGuardMiddleware:
    """Tracks per-run USD spend and halts execution cleanly before exceeding cap."""

    def __init__(self, *, migration_id: str, max_run_budget_usd: float | None) -> None:
        self.migration_id = migration_id
        self.max_run_budget_usd = max_run_budget_usd
        self.spent_usd: float = 0.0
        self.entries: list[CostEntrySummary] = []

    def check_before_call(self, estimated_cost_usd: float = 0.0) -> None:
        if self.max_run_budget_usd is None:
            return
        if self.spent_usd + estimated_cost_usd > self.max_run_budget_usd:
            record_security_event("budget_cap_exceeded")
            raise BudgetExceededError(
                spent_usd=self.spent_usd + estimated_cost_usd,
                max_budget_usd=self.max_run_budget_usd,
                migration_id=self.migration_id,
            )

    def record_usage(
        self,
        *,
        wave_index: int | None,
        provider: ProviderName,
        model: str,
        tier: ModelTier,
        input_tokens: int,
        output_tokens: int,
        cached_tokens: int = 0,
        fallback_applied: bool = False,
    ) -> CostEntrySummary:
        cost = calculate_cost_usd(
            provider=provider,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_tokens=cached_tokens,
        )
        self.spent_usd = round(self.spent_usd + cost, 6)
        entry = CostEntrySummary(
            wave_index=wave_index,
            provider=provider,
            model=model,
            tier=tier,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_tokens=cached_tokens,
            cost_usd=cost,
            fallback_applied=fallback_applied,
        )
        self.entries.append(entry)

        LLM_CALLS_TOTAL.labels(
            provider=provider,
            model=model,
            tier=tier,
            fallback=str(fallback_applied).lower(),
        ).inc()
        LLM_COST_USD_TOTAL.labels(provider=provider, model=model).inc(cost)
        LLM_TOKENS_TOTAL.labels(provider=provider, direction="input").inc(input_tokens)
        LLM_TOKENS_TOTAL.labels(provider=provider, direction="output").inc(output_tokens)
        if cached_tokens:
            LLM_TOKENS_TOTAL.labels(provider=provider, direction="cached").inc(cached_tokens)

        if self.max_run_budget_usd is not None and self.spent_usd > self.max_run_budget_usd:
            record_security_event("budget_cap_exceeded")
            raise BudgetExceededError(
                spent_usd=self.spent_usd,
                max_budget_usd=self.max_run_budget_usd,
                migration_id=self.migration_id,
            )
        return entry

    def wave_cost_usd(self, wave_index: int) -> float:
        return round(
            sum(e.cost_usd for e in self.entries if e.wave_index == wave_index),
            6,
        )


# ---------------------------------------------------------------------------
# Local-Pinned 768d Embeddings (never invalidated by chat LLM switches)
# ---------------------------------------------------------------------------


class LocalPinnedEmbeddings:
    """Local-pinned 768d embeddings using Ollama nomic-embed-text or deterministic fallback.

    Always produces L2-normalized 768-dimensional float vectors regardless of which
    chat LLM provider (Ollama, Anthropic, OpenAI, OpenAI-compatible) is active.
    """

    DIMENSIONS: int = 768

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._model = settings.ollama_embed_model
        self._base_url = settings.ollama_base_url.rstrip("/")

    def embed_text(self, text: str) -> list[float]:
        """Generate a 768d embedding vector synchronously."""
        if self._settings.ollama_embeddings_remote:
            vec = self._try_ollama_embed(text)
            if vec is not None and len(vec) == self.DIMENSIONS:
                return vec
        return self._deterministic_768d(text)

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Generate 768d embedding vectors for a batch of texts."""
        return [self.embed_text(t) for t in texts]

    def _try_ollama_embed(self, text: str) -> list[float] | None:
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.post(
                    f"{self._base_url}/api/embeddings",
                    json={"model": self._model, "prompt": text},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    embedding = data.get("embedding")
                    if isinstance(embedding, list) and len(embedding) == self.DIMENSIONS:
                        return [float(x) for x in embedding]
        except Exception:
            return None
        return None

    @classmethod
    def _deterministic_768d(cls, text: str) -> list[float]:
        """Deterministic feature-hashed 768d dense vector preserving token & trigram similarity."""
        vec = [0.0] * cls.DIMENSIONS
        normalized = text.lower()
        tokens = re.findall(r"[a-z0-9_]+", normalized)
        if not tokens:
            vec[0] = 1.0
            return vec

        # Unigrams + bigrams + character trigrams for robust lexical/semantic cosine similarity
        features: list[tuple[str, float]] = []
        for tok in tokens:
            features.append((f"w:{tok}", 2.0))
            if len(tok) >= 4:
                for i in range(len(tok) - 2):
                    features.append((f"c:{tok[i : i + 3]}", 0.5))
        for a, b in zip(tokens, tokens[1:], strict=False):
            features.append((f"b:{a}_{b}", 1.5))

        for feat, weight in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % cls.DIMENSIONS
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign * weight

        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0.0:
            vec[0] = 1.0
            return vec
        return [v / norm for v in vec]


# ---------------------------------------------------------------------------
# Provider Availability & Multi-Provider Router
# ---------------------------------------------------------------------------


def build_cag_prefix_config(
    *,
    provider: ProviderName,
    settings: Settings,
    cache_key: str = "migrateforge-cag-v1",
) -> dict[str, Any]:
    """Build provider-native prompt caching (CAG) configuration."""
    if provider == "ollama":
        return {
            "mode": "ollama_kv_prefix",
            "keep_alive": settings.ollama_keep_alive,
        }
    if provider == "anthropic":
        return {
            "mode": "anthropic_ephemeral_cache",
            "cache_control": {"type": "ephemeral"},
        }
    if provider == "openai":
        return {
            "mode": "openai_auto_prefix_cache",
            "prompt_cache_key": cache_key,
        }
    return {
        "mode": "prefix_reuse",
        "prompt_cache_key": cache_key,
    }


def get_provider_availability(settings: Settings) -> ProvidersResponse:
    """Return configured provider capabilities and pricing. NEVER exposes raw API keys."""
    ollama_models = (
        [settings.ollama_lite_fast_model, settings.ollama_lite_coding_model]
        if settings.ollama_profile == "lite"
        else [settings.ollama_fast_model, settings.ollama_coding_model]
    )
    anthropic_models = [
        "claude-3-5-haiku-latest",
        "claude-sonnet-4-20250514",
        "claude-3-7-sonnet-latest",
    ]
    openai_models = [
        "gpt-4.1-mini",
        "gpt-4.1",
        "o3-mini",
    ]
    compat_models = [
        settings.openai_compat_fast_model,
        settings.openai_compat_coding_model,
    ]

    def _pricing_for(models: list[str]) -> dict[str, ModelPricing]:
        return {m: MODEL_PRICING_USD.get(m, DEFAULT_CLOUD_FALLBACK_PRICING) for m in models}

    anthropic_configured = bool(
        settings.anthropic_api_key and settings.anthropic_api_key.get_secret_value().strip()
    )
    openai_configured = bool(
        settings.openai_api_key and settings.openai_api_key.get_secret_value().strip()
    )
    compat_configured = bool(
        settings.openai_compat_base_url
        and settings.openai_compat_api_key
        and settings.openai_compat_api_key.get_secret_value().strip()
    )

    providers = [
        ProviderAvailability(
            provider="ollama",
            display_name="Local Ollama (Zero-Key Default)",
            configured=True,
            is_local=True,
            models=ollama_models,
            default_fast_model=settings.active_ollama_fast_model,
            default_coding_model=settings.active_ollama_coding_model,
            prompt_caching_mode="ollama_kv_prefix",
            pricing_per_1m_tokens=_pricing_for(ollama_models),
            notes="100% local execution with KV-prefix caching and $0.00 cost.",
        ),
        ProviderAvailability(
            provider="anthropic",
            display_name="Anthropic Claude",
            configured=anthropic_configured,
            is_local=False,
            models=anthropic_models,
            default_fast_model=settings.anthropic_fast_model,
            default_coding_model=settings.anthropic_coding_model,
            prompt_caching_mode="anthropic_ephemeral_cache",
            pricing_per_1m_tokens=_pricing_for(anthropic_models),
            notes="Server-side ANTHROPIC_API_KEY with ephemeral prompt caching and Presidio PII scrubbing.",
        ),
        ProviderAvailability(
            provider="openai",
            display_name="OpenAI",
            configured=openai_configured,
            is_local=False,
            models=openai_models,
            default_fast_model=settings.openai_fast_model,
            default_coding_model=settings.openai_coding_model,
            prompt_caching_mode="openai_auto_prefix_cache",
            pricing_per_1m_tokens=_pricing_for(openai_models),
            notes="Server-side OPENAI_API_KEY with automatic prefix caching and Presidio PII scrubbing.",
        ),
        ProviderAvailability(
            provider="openai_compatible",
            display_name="OpenAI-Compatible (OpenRouter / vLLM / Together)",
            configured=compat_configured,
            is_local=False,
            models=compat_models,
            default_fast_model=settings.openai_compat_fast_model,
            default_coding_model=settings.openai_compat_coding_model,
            prompt_caching_mode="prefix_reuse",
            pricing_per_1m_tokens=_pricing_for(compat_models),
            notes="Server-side OPENAI_COMPAT_BASE_URL + OPENAI_COMPAT_API_KEY for hosted open-weight models.",
        ),
    ]

    default_routing = ProviderRoutingConfig(
        fast_provider="ollama",
        fast_model=settings.active_ollama_fast_model,
        coding_provider="ollama",
        coding_model=settings.active_ollama_coding_model,
        max_run_budget_usd=settings.default_max_run_budget_usd,
        allow_cloud_override_on_restricted=False,
    )

    return ProvidersResponse(
        providers=providers,
        default_routing=default_routing,
        embeddings_model=settings.ollama_embed_model,
        embeddings_dimensions=LocalPinnedEmbeddings.DIMENSIONS,
        ollama_profile=settings.ollama_profile,
        restricted_clearance_blocks_cloud_by_default=True,
    )


@dataclass(slots=True)
class ResolvedTierRoute:
    """Resolved effective provider & model for one tier after privacy/clearance checks."""

    provider: ProviderName
    model: str
    cag_config: dict[str, Any]
    fallback_applied: bool = False
    fallback_reason: str | None = None


@dataclass(slots=True)
class GuardedLLMResult:
    """Result returned by MultiProviderLLMRouter.invoke_guarded."""

    content: str
    provider: ProviderName
    model: str
    tier: ModelTier
    input_tokens: int
    output_tokens: int
    cached_tokens: int
    cost_usd: float
    fallback_applied: bool
    fallback_reason: str | None
    pii_redactions: int
    cag_mode: PromptCachingMode | str


class MultiProviderLLMRouter:
    """Factory and guarded executor for Ollama, Anthropic, OpenAI, and OpenAI-compatible LLMs."""

    def __init__(
        self,
        settings: Settings,
        *,
        scrubber: PIIScrubber | None = None,
        tracer: LangfuseTracerHook | None = None,
        override_chat_model: BaseChatModel | None = None,
    ) -> None:
        self._settings = settings
        self._scrubber = scrubber or PIIScrubber(prefer_presidio=True)
        self._tracer = tracer or LangfuseTracerHook(settings)
        self._override_chat_model = override_chat_model
        self._logger = get_logger("migrateforge.llm_router")

    @property
    def scrubber(self) -> PIIScrubber:
        return self._scrubber

    def _is_provider_configured(self, provider: ProviderName) -> bool:
        if provider == "ollama":
            return True
        if provider == "anthropic":
            return bool(
                self._settings.anthropic_api_key
                and self._settings.anthropic_api_key.get_secret_value().strip()
            )
        if provider == "openai":
            return bool(
                self._settings.openai_api_key
                and self._settings.openai_api_key.get_secret_value().strip()
            )
        if provider == "openai_compatible":
            return bool(
                self._settings.openai_compat_base_url
                and self._settings.openai_compat_api_key
                and self._settings.openai_compat_api_key.get_secret_value().strip()
            )
        return False

    def resolve_tier(
        self,
        *,
        tier: ModelTier,
        routing: ProviderRoutingConfig,
        clearance: ClearanceLevel,
    ) -> ResolvedTierRoute:
        """Apply restricted-clearance guard and credential checks to resolve effective provider."""
        requested_provider: ProviderName = (
            routing.fast_provider if tier == "fast" else routing.coding_provider
        )
        requested_model: str = routing.fast_model if tier == "fast" else routing.coding_model
        local_fallback_model = (
            self._settings.active_ollama_fast_model
            if tier == "fast"
            else self._settings.active_ollama_coding_model
        )

        # Policy 1: Restricted clearance blocks cloud providers unless explicitly overridden
        if (
            clearance == ClearanceLevel.RESTRICTED
            and requested_provider != "ollama"
            and not routing.allow_cloud_override_on_restricted
        ):
            record_security_event("restricted_cloud_blocked_fallback_ollama")
            self._logger.warning(
                "restricted_clearance_cloud_blocked",
                requested_provider=requested_provider,
                fallback_provider="ollama",
                fallback_model=local_fallback_model,
            )
            return ResolvedTierRoute(
                provider="ollama",
                model=local_fallback_model,
                cag_config=build_cag_prefix_config(provider="ollama", settings=self._settings),
                fallback_applied=True,
                fallback_reason="restricted_clearance_cloud_blocked",
            )

        # Policy 2: If cloud provider key is missing on server, gracefully fall back to local Ollama
        if not self._is_provider_configured(requested_provider) and self._override_chat_model is None:
            record_security_event("unconfigured_provider_fallback_ollama")
            return ResolvedTierRoute(
                provider="ollama",
                model=local_fallback_model,
                cag_config=build_cag_prefix_config(provider="ollama", settings=self._settings),
                fallback_applied=True,
                fallback_reason=f"provider_{requested_provider}_not_configured",
            )

        return ResolvedTierRoute(
            provider=requested_provider,
            model=requested_model,
            cag_config=build_cag_prefix_config(provider=requested_provider, settings=self._settings),
            fallback_applied=False,
            fallback_reason=None,
        )

    def resolve_effective_providers(
        self,
        *,
        routing: ProviderRoutingConfig,
        clearance: ClearanceLevel,
    ) -> EffectiveProviderInfo:
        """Resolve both fast and coding tiers for API status reporting."""
        fast = self.resolve_tier(tier="fast", routing=routing, clearance=clearance)
        coding = self.resolve_tier(tier="coding", routing=routing, clearance=clearance)
        reasons = [r for r in (fast.fallback_reason, coding.fallback_reason) if r]
        return EffectiveProviderInfo(
            fast_provider=fast.provider,
            fast_model=fast.model,
            coding_provider=coding.provider,
            coding_model=coding.model,
            fallback_applied=fast.fallback_applied or coding.fallback_applied,
            fallback_reason="; ".join(dict.fromkeys(reasons)) if reasons else None,
        )

    def create_chat_model(
        self,
        *,
        tier: ModelTier,
        routing: ProviderRoutingConfig,
        clearance: ClearanceLevel,
        temperature: float = 0.0,
    ) -> tuple[BaseChatModel, ResolvedTierRoute]:
        """Instantiate the LangChain v1 chat model for the resolved provider."""
        route = self.resolve_tier(tier=tier, routing=routing, clearance=clearance)

        if self._override_chat_model is not None:
            return self._override_chat_model, route

        if route.provider == "ollama":
            from langchain_ollama import ChatOllama

            model: BaseChatModel = ChatOllama(
                model=route.model,
                base_url=self._settings.ollama_base_url,
                temperature=temperature,
                keep_alive=self._settings.ollama_keep_alive,
            )
            return model, route

        if route.provider == "anthropic":
            from langchain_anthropic import ChatAnthropic

            model = ChatAnthropic(
                model_name=route.model,
                api_key=self._settings.anthropic_api_key,
                temperature=temperature,
                timeout=60,
                stop=None,
            )
            return model, route

        if route.provider == "openai":
            from langchain_openai import ChatOpenAI

            model = ChatOpenAI(
                model=route.model,
                api_key=self._settings.openai_api_key,
                temperature=temperature,
            )
            return model, route

        # openai_compatible (OpenRouter, vLLM, Together, etc.)
        from langchain_openai import ChatOpenAI

        model = ChatOpenAI(
            model=route.model,
            api_key=self._settings.openai_compat_api_key,
            base_url=self._settings.openai_compat_base_url,
            temperature=temperature,
        )
        return model, route

    def prepare_messages_for_route(
        self,
        *,
        system_prefix: str,
        user_prompt: str,
        route: ResolvedTierRoute,
    ) -> tuple[list[BaseMessage], int]:
        """Apply provider-native CAG formatting and Presidio PII scrubbing before cloud calls."""
        pii_redactions = 0
        effective_system = system_prefix
        effective_user = user_prompt

        if route.provider != "ollama":
            sys_scrub = self._scrubber.scrub(effective_system)
            usr_scrub = self._scrubber.scrub(effective_user)
            effective_system = sys_scrub.scrubbed_text
            effective_user = usr_scrub.scrubbed_text
            pii_redactions = sys_scrub.redactions_count + usr_scrub.redactions_count

        if route.provider == "anthropic":
            # Anthropic provider-native ephemeral prompt caching on stable CAG system prefix
            sys_msg = SystemMessage(
                content=[
                    {
                        "type": "text",
                        "text": effective_system,
                        "cache_control": {"type": "ephemeral"},
                    }
                ]
            )
        else:
            sys_msg = SystemMessage(content=effective_system)

        return [sys_msg, HumanMessage(content=effective_user)], pii_redactions

    async def invoke_guarded(
        self,
        *,
        migration_id: str,
        wave_index: int | None,
        tier: ModelTier,
        routing: ProviderRoutingConfig,
        clearance: ClearanceLevel,
        system_prefix: str,
        user_prompt: str,
        budget_guard: BudgetGuardMiddleware,
        fallback_deterministic_response: str | None = None,
    ) -> GuardedLLMResult:
        """Invoke resolved chat model with PII scrubbing, CAG prefix, and budget enforcement."""
        budget_guard.check_before_call()
        model, route = self.create_chat_model(
            tier=tier,
            routing=routing,
            clearance=clearance,
        )
        messages, pii_redactions = self.prepare_messages_for_route(
            system_prefix=system_prefix,
            user_prompt=user_prompt,
            route=route,
        )

        # Estimate input tokens conservatively before calling
        est_input = max(1, (len(system_prefix) + len(user_prompt)) // 4)
        est_cached = max(0, len(system_prefix) // 4) if len(system_prefix) > 128 else 0
        est_pre_cost = calculate_cost_usd(
            provider=route.provider,
            model=route.model,
            input_tokens=est_input,
            output_tokens=256,
            cached_tokens=est_cached,
        )
        budget_guard.check_before_call(est_pre_cost)

        input_tokens = est_input
        output_tokens = 0
        cached_tokens = est_cached
        content = ""

        try:
            response = await model.ainvoke(messages)
            if isinstance(response, AIMessage):
                content = response.content if isinstance(response.content, str) else str(response.content)
                usage = getattr(response, "usage_metadata", None) or {}
                if isinstance(usage, dict) and usage:
                    input_tokens = int(usage.get("input_tokens", est_input))
                    output_tokens = int(usage.get("output_tokens", max(1, len(content) // 4)))
                    input_details = usage.get("input_token_details") or {}
                    if isinstance(input_details, dict) and "cache_read" in input_details:
                        cached_tokens = int(input_details["cache_read"])
                else:
                    output_tokens = max(1, len(content) // 4)
            else:
                content = str(response)
                output_tokens = max(1, len(content) // 4)
        except Exception as exc:
            if fallback_deterministic_response is not None:
                self._logger.info(
                    "llm_offline_deterministic_fallback",
                    provider=route.provider,
                    model=route.model,
                    reason=str(exc),
                )
                content = fallback_deterministic_response
                output_tokens = max(1, len(content) // 4)
            else:
                raise

        entry = budget_guard.record_usage(
            wave_index=wave_index,
            provider=route.provider,
            model=route.model,
            tier=tier,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_tokens=cached_tokens,
            fallback_applied=route.fallback_applied,
        )

        self._tracer.record_generation(
            migration_id=migration_id,
            wave_index=wave_index,
            provider=route.provider,
            model=route.model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_tokens=cached_tokens,
            cost_usd=entry.cost_usd,
        )

        return GuardedLLMResult(
            content=content,
            provider=route.provider,
            model=route.model,
            tier=tier,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_tokens=cached_tokens,
            cost_usd=entry.cost_usd,
            fallback_applied=route.fallback_applied,
            fallback_reason=route.fallback_reason,
            pii_redactions=pii_redactions,
            cag_mode=str(route.cag_config.get("mode", "prefix_reuse")),
        )
