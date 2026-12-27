"""Structured JSON logging (structlog), Prometheus metrics, and optional Langfuse v4 hook."""

from __future__ import annotations

import importlib
import logging
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from typing import Any

import structlog
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)

from app.core.config import Settings

# Dedicated registry avoids duplicate-metric errors during pytest reloads
METRICS_REGISTRY = CollectorRegistry(auto_describe=True)

MIGRATIONS_TOTAL = Counter(
    "migrateforge_migrations_total",
    "Total migration runs by track and terminal status",
    ["track", "status"],
    registry=METRICS_REGISTRY,
)

WAVES_TOTAL = Counter(
    "migrateforge_waves_total",
    "Total migration waves processed by track, wave_kind, and status",
    ["track", "wave_kind", "status"],
    registry=METRICS_REGISTRY,
)

LLM_CALLS_TOTAL = Counter(
    "migrateforge_llm_calls_total",
    "Total LLM calls by provider, model, tier, and whether fallback occurred",
    ["provider", "model", "tier", "fallback"],
    registry=METRICS_REGISTRY,
)

LLM_COST_USD_TOTAL = Counter(
    "migrateforge_llm_cost_usd_total",
    "Cumulative USD cost of LLM calls by provider and model",
    ["provider", "model"],
    registry=METRICS_REGISTRY,
)

LLM_TOKENS_TOTAL = Counter(
    "migrateforge_llm_tokens_total",
    "Cumulative LLM tokens by provider and direction (input, output, cached)",
    ["provider", "direction"],
    registry=METRICS_REGISTRY,
)

SANDBOX_DURATION_SECONDS = Histogram(
    "migrateforge_sandbox_duration_seconds",
    "Sandbox verification execution latency in seconds",
    ["track", "stage"],
    registry=METRICS_REGISTRY,
)

SECURITY_EVENTS_TOTAL = Counter(
    "migrateforge_security_events_total",
    "Security and privacy guard events (PII redactions, cloud blocks, prompt injections)",
    ["event_type"],
    registry=METRICS_REGISTRY,
)


def configure_logging(debug: bool = False) -> None:
    """Configure structlog for JSON structured output."""
    logging.basicConfig(
        format="%(message)s",
        level=logging.DEBUG if debug else logging.INFO,
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            logging.DEBUG if debug else logging.INFO
        ),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str = "migrateforge") -> structlog.stdlib.BoundLogger:
    """Return a structured logger bound with component name."""
    return structlog.get_logger(name)


def record_security_event(event_type: str) -> None:
    """Increment security counter for auditability and Prometheus alerting."""
    SECURITY_EVENTS_TOTAL.labels(event_type=event_type).inc()


def render_prometheus_metrics() -> tuple[bytes, str]:
    """Render Prometheus metrics payload and content type."""
    return generate_latest(METRICS_REGISTRY), CONTENT_TYPE_LATEST


class LangfuseTracerHook:
    """Optional OTel / Langfuse v4 tracer hook with graceful local no-op fallback."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: Any | None = None
        self._enabled = False
        self._logger = get_logger("migrateforge.telemetry")

        if settings.langfuse_public_key and settings.langfuse_secret_key and settings.langfuse_host:
            try:
                langfuse_mod = importlib.import_module("langfuse")
                self._client = langfuse_mod.Langfuse(
                    public_key=settings.langfuse_public_key,
                    secret_key=settings.langfuse_secret_key.get_secret_value(),
                    host=settings.langfuse_host,
                )
                self._enabled = True
            except Exception as exc:
                self._logger.info("langfuse_unavailable_using_noop", reason=str(exc))

    @property
    def enabled(self) -> bool:
        return self._enabled

    @contextmanager
    def trace_wave(
        self,
        *,
        migration_id: str,
        wave_index: int,
        track: str,
        metadata: dict[str, Any] | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Context manager capturing wave span metadata and emitting to Langfuse if enabled."""
        span_data: dict[str, Any] = {
            "migration_id": migration_id,
            "wave_index": wave_index,
            "track": track,
            "metadata": metadata or {},
        }
        trace = None
        if self._enabled and self._client is not None:
            try:
                trace = self._client.trace(
                    name=f"migration-{migration_id}-wave-{wave_index}",
                    metadata=span_data,
                )
            except Exception:
                trace = None
        try:
            yield span_data
        finally:
            if trace is not None:
                with suppress(Exception):
                    trace.update(output=span_data)

    def record_generation(
        self,
        *,
        migration_id: str,
        wave_index: int | None,
        provider: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        cached_tokens: int,
        cost_usd: float,
    ) -> None:
        """Record LLM generation metrics to Langfuse if enabled."""
        if not self._enabled or self._client is None:
            return
        with suppress(Exception):
            self._client.generation(
                name=f"{provider}:{model}",
                model=model,
                usage={
                    "input": input_tokens,
                    "output": output_tokens,
                    "total": input_tokens + output_tokens,
                    "total_cost": cost_usd,
                },
                metadata={
                    "migration_id": migration_id,
                    "wave_index": wave_index,
                    "provider": provider,
                    "cached_tokens": cached_tokens,
                },
            )
