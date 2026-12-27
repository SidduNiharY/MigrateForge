"""Shared pytest fixtures including RecordedChatModel for zero-LLM deterministic tests."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from langchain_core.callbacks.manager import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import PrivateAttr, SecretStr

from app.api.app import create_app
from app.core.config import Settings
from app.core.llm_router import MultiProviderLLMRouter
from app.core.security import ClearanceLevel, sign_persona_headers


class RecordedChatModel(BaseChatModel):
    """Deterministic LangChain BaseChatModel replaying scripted responses for CI tests."""

    responses: list[str]
    input_tokens_per_call: int = 800
    output_tokens_per_call: int = 300
    cached_tokens_per_call: int = 400
    _call_index: int = PrivateAttr(default=0)
    _recorded_messages: list[list[BaseMessage]] = PrivateAttr(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "recorded-chat-model"

    @property
    def recorded_messages(self) -> list[list[BaseMessage]]:
        return self._recorded_messages

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self._recorded_messages.append(list(messages))
        idx = min(self._call_index, len(self.responses) - 1)
        self._call_index += 1
        text = self.responses[idx]
        ai_msg = AIMessage(
            content=text,
            usage_metadata={
                "input_tokens": self.input_tokens_per_call,
                "output_tokens": self.output_tokens_per_call,
                "total_tokens": self.input_tokens_per_call + self.output_tokens_per_call,
                "input_token_details": {"cache_read": self.cached_tokens_per_call},
            },
        )
        return ChatResult(generations=[ChatGeneration(message=ai_msg)])


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    repo_root = Path(__file__).resolve().parents[2]
    return Settings(
        environment="test",
        database_url="sqlite+aiosqlite:///:memory:",
        sandbox_mode="local_mock",
        prefer_remote_mcp=False,
        connect_falkordb=False,
        artifacts_dir=str(tmp_path / "artifacts"),
        demo_env_dir=str(repo_root / "demo_env"),
        skills_dir=str(repo_root / "skills"),
        anthropic_api_key=SecretStr("sk-ant-test-secret-do-not-leak-12345"),
        openai_api_key=SecretStr("sk-proj-test-secret-do-not-leak-67890"),
        openai_compat_base_url="https://openrouter.example/api/v1",
        openai_compat_api_key=SecretStr("sk-or-test-secret-do-not-leak-abcde"),
        persona_signing_secret=SecretStr("test-persona-signing-secret"),
    )


@pytest.fixture
def recorded_model() -> RecordedChatModel:
    return RecordedChatModel(
        responses=[
            "Mapping plan grounded in official migration guide.",
            "diff --git a/shared/schemas.py b/shared/schemas.py\n"
            "--- a/shared/schemas.py\n"
            "+++ b/shared/schemas.py\n"
            "@@ -1,3 +1,3 @@\n"
            "-class Config:\n"
            "-    orm_mode = True\n"
            "+model_config = ConfigDict(from_attributes=True)\n",
        ]
    )


@pytest.fixture
def signed_headers(test_settings: Settings) -> dict[str, str]:
    return sign_persona_headers(
        tenant_id="acme-eng",
        clearance=ClearanceLevel.INTERNAL,
        user_id="alice",
        secret=test_settings.persona_signing_secret.get_secret_value(),
    )


@pytest.fixture
def restricted_headers(test_settings: Settings) -> dict[str, str]:
    return sign_persona_headers(
        tenant_id="acme-eng",
        clearance=ClearanceLevel.RESTRICTED,
        user_id="sec-lead",
        secret=test_settings.persona_signing_secret.get_secret_value(),
    )


@pytest.fixture
async def api_client(
    test_settings: Settings,
    recorded_model: RecordedChatModel,
) -> AsyncIterator[httpx.AsyncClient]:
    router = MultiProviderLLMRouter(test_settings, override_chat_model=recorded_model)
    app = create_app(settings=test_settings, llm_router=router)
    await app.state.db.initialize()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client
    await app.state.db.close()
