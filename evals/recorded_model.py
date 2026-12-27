"""Deterministic cassette loader and player for zero-LLM fork-safe CI replay.

Supports both Track A (Python in-place upgrades) and Track B (Frontend
modernization) multi-wave runs without requiring live LLM API keys or Ollama.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_CASSETTES_DIR = Path(__file__).resolve().parent / "cassettes"

SCENARIO_CASSETTE_MAP: dict[str, str] = {
    "01-pydantic-v1-to-v2": "scenario_01_pydantic_v1_to_v2.json",
    "07-security-rls-pii-cloud-guard": "scenario_07_security_guard.json",
    "08-html-css-js-to-react-vite": "scenario_08_html_to_react_vite.json",
}


class CassetteExhaustedError(RuntimeError):
    """Raised when a cassette has no remaining interactions to replay."""


@dataclass(frozen=True)
class CassetteInteraction:
    """Single recorded LLM request/response interaction inside a cassette."""

    step_id: str
    wave_index: int
    role: str
    response_text: str
    prompt_contains: tuple[str, ...] = ()
    structured_payload: dict[str, Any] = field(default_factory=dict)
    provider: str = "recorded"
    model: str = "recorded"
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cached_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CassetteInteraction:
        return cls(
            step_id=str(data["step_id"]),
            wave_index=int(data.get("wave_index", 1)),
            role=str(data.get("role", "coding_agent")),
            response_text=str(data["response_text"]),
            prompt_contains=tuple(str(item) for item in data.get("prompt_contains", [])),
            structured_payload=dict(data.get("structured_payload", {})),
            provider=str(data.get("provider", "recorded")),
            model=str(data.get("model", "recorded")),
            prompt_tokens=int(data.get("prompt_tokens", 0)),
            completion_tokens=int(data.get("completion_tokens", 0)),
            cached_tokens=int(data.get("cached_tokens", 0)),
            cost_usd=float(data.get("cost_usd", 0.0)),
            latency_ms=int(data.get("latency_ms", 0)),
        )


@dataclass(frozen=True)
class Cassette:
    """Recorded multi-wave scenario cassette."""

    cassette_id: str
    scenario_id: str
    track: str
    provider: str
    model: str
    recorded_at: str
    interactions: tuple[CassetteInteraction, ...]
    wave_outcomes: tuple[dict[str, Any], ...] = ()
    security_checks: dict[str, bool] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Cassette:
        return cls(
            cassette_id=str(data["cassette_id"]),
            scenario_id=str(data["scenario_id"]),
            track=str(data["track"]),
            provider=str(data.get("provider", "recorded")),
            model=str(data.get("model", "recorded")),
            recorded_at=str(data.get("recorded_at", "")),
            interactions=tuple(
                CassetteInteraction.from_dict(item) for item in data.get("interactions", [])
            ),
            wave_outcomes=tuple(dict(item) for item in data.get("wave_outcomes", [])),
            security_checks={
                str(k): bool(v) for k, v in dict(data.get("security_checks", {})).items()
            },
        )

    @classmethod
    def load(cls, path: Path | str) -> Cassette:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls.from_dict(raw)

    @property
    def total_prompt_tokens(self) -> int:
        return sum(i.prompt_tokens for i in self.interactions)

    @property
    def total_completion_tokens(self) -> int:
        return sum(i.completion_tokens for i in self.interactions)

    @property
    def total_cached_tokens(self) -> int:
        return sum(i.cached_tokens for i in self.interactions)

    @property
    def cache_hit_ratio(self) -> float:
        if self.total_prompt_tokens == 0:
            return 0.0
        return self.total_cached_tokens / self.total_prompt_tokens

    @property
    def total_cost_usd(self) -> float:
        return round(sum(i.cost_usd for i in self.interactions), 6)


@dataclass(frozen=True)
class RecordedResponse:
    """Lightweight LangChain-compatible response object."""

    content: str
    response_metadata: dict[str, Any] = field(default_factory=dict)
    usage_metadata: dict[str, int] = field(default_factory=dict)
    step_id: str = ""
    wave_index: int = 1
    structured_payload: dict[str, Any] = field(default_factory=dict)


def _flatten_prompt(prompt: Any) -> str:
    """Normalize string, dict, or message-list inputs into plain text."""
    if isinstance(prompt, str):
        return prompt
    if isinstance(prompt, list):
        parts: list[str] = []
        for item in prompt:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                parts.append(str(item.get("content", "")))
            elif isinstance(item, tuple) and len(item) >= 2:
                parts.append(str(item[1]))
            else:
                parts.append(str(getattr(item, "content", item)))
        return "\n".join(parts)
    if isinstance(prompt, dict):
        return json.dumps(prompt, sort_keys=True)
    return str(getattr(prompt, "content", prompt))


class _StructuredOutputPlayer:
    """Wrapper mimicking LangChain's `.with_structured_output(schema)`."""

    def __init__(self, parent: RecordedChatModel, schema: Any) -> None:
        self._parent = parent
        self._schema = schema

    def invoke(self, prompt: Any, **kwargs: Any) -> Any:
        response = self._parent.invoke(prompt, **kwargs)
        payload = response.structured_payload or {"content": response.content}
        if hasattr(self._schema, "model_validate"):
            return self._schema.model_validate(payload)
        return payload

    async def ainvoke(self, prompt: Any, **kwargs: Any) -> Any:
        return self.invoke(prompt, **kwargs)


class RecordedChatModel:
    """Deterministic cassette-backed chat model for zero-LLM CI and eval replay."""

    def __init__(
        self,
        cassette: Cassette,
        *,
        strict_order: bool = True,
        loop: bool = False,
    ) -> None:
        self.cassette = cassette
        self.strict_order = strict_order
        self.loop = loop
        self._cursor = 0
        self.call_history: list[str] = []

    @classmethod
    def from_file(
        cls,
        path: Path | str,
        *,
        strict_order: bool = True,
        loop: bool = False,
    ) -> RecordedChatModel:
        return cls(Cassette.load(path), strict_order=strict_order, loop=loop)

    @classmethod
    def from_scenario(
        cls,
        scenario_id: str,
        *,
        cassettes_dir: Path | str = DEFAULT_CASSETTES_DIR,
        strict_order: bool = True,
        loop: bool = False,
    ) -> RecordedChatModel:
        filename = SCENARIO_CASSETTE_MAP.get(scenario_id)
        if not filename:
            raise FileNotFoundError(
                f"No cassette registered for scenario '{scenario_id}'. "
                f"Available: {sorted(SCENARIO_CASSETTE_MAP)}"
            )
        return cls.from_file(Path(cassettes_dir) / filename, strict_order=strict_order, loop=loop)

    @property
    def remaining(self) -> int:
        return max(0, len(self.cassette.interactions) - self._cursor)

    @property
    def exhausted(self) -> bool:
        return not self.loop and self._cursor >= len(self.cassette.interactions)

    def reset(self) -> None:
        self._cursor = 0
        self.call_history.clear()

    def _select_interaction(self, prompt_text: str) -> CassetteInteraction:
        interactions = self.cassette.interactions
        if not interactions:
            raise CassetteExhaustedError(f"Cassette '{self.cassette.cassette_id}' is empty.")

        if self.strict_order:
            if self._cursor >= len(interactions):
                if self.loop:
                    self._cursor = 0
                else:
                    raise CassetteExhaustedError(
                        f"Cassette '{self.cassette.cassette_id}' exhausted after "
                        f"{len(interactions)} interactions."
                    )
            item = interactions[self._cursor]
            self._cursor += 1
            return item

        lowered = prompt_text.lower()
        for idx, item in enumerate(interactions):
            if item.prompt_contains and all(
                needle.lower() in lowered for needle in item.prompt_contains
            ):
                self._cursor = max(self._cursor, idx + 1)
                return item

        if self._cursor < len(interactions):
            item = interactions[self._cursor]
            self._cursor += 1
            return item

        if self.loop:
            self._cursor = 1
            return interactions[0]

        raise CassetteExhaustedError(
            f"No matching interaction found in cassette '{self.cassette.cassette_id}'."
        )

    def invoke(self, prompt: Any, **_: Any) -> RecordedResponse:
        prompt_text = _flatten_prompt(prompt)
        self.call_history.append(prompt_text)
        item = self._select_interaction(prompt_text)
        return RecordedResponse(
            content=item.response_text,
            response_metadata={
                "provider": item.provider,
                "model": item.model,
                "cassette_id": self.cassette.cassette_id,
                "step_id": item.step_id,
                "wave_index": item.wave_index,
                "cost_usd": item.cost_usd,
                "latency_ms": item.latency_ms,
                "recorded": True,
            },
            usage_metadata={
                "input_tokens": item.prompt_tokens,
                "output_tokens": item.completion_tokens,
                "total_tokens": item.prompt_tokens + item.completion_tokens,
                "cached_tokens": item.cached_tokens,
            },
            step_id=item.step_id,
            wave_index=item.wave_index,
            structured_payload=dict(item.structured_payload),
        )

    async def ainvoke(self, prompt: Any, **kwargs: Any) -> RecordedResponse:
        return self.invoke(prompt, **kwargs)

    def with_structured_output(self, schema: Any) -> _StructuredOutputPlayer:
        return _StructuredOutputPlayer(self, schema)
