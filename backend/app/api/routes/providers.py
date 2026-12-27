"""Provider availability (NO API keys) and seeded scenarios routes."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.api.scenarios import SEEDED_SCENARIOS
from app.core.llm_router import get_provider_availability
from app.schemas.migration import ScenariosResponse
from app.schemas.providers import ProvidersResponse

router = APIRouter(prefix="/api", tags=["catalog"])


@router.get("/providers", response_model=ProvidersResponse)
async def list_providers(request: Request) -> ProvidersResponse:
    """Return configured LLM provider capabilities, models, and USD pricing.

    NEVER exposes raw API keys or secrets.
    """
    return get_provider_availability(request.app.state.settings)


@router.get("/scenarios", response_model=ScenariosResponse)
async def list_scenarios() -> ScenariosResponse:
    """Return all 10 seeded demo scenarios (7 Python/Security + 3 Web Modernization)."""
    return ScenariosResponse(scenarios=SEEDED_SCENARIOS)
