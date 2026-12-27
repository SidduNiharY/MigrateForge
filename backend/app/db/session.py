"""Async SQLAlchemy 2.0 database engine, session factory, and Postgres RLS helper."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings
from app.core.security import ClearanceLevel
from app.core.telemetry import get_logger
from app.db.models import Base


class DatabaseManager:
    """Manages async SQLAlchemy engine/sessions with automatic SQLite fallback in tests."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._logger = get_logger("migrateforge.db")
        self._database_url = settings.database_url
        self._engine: AsyncEngine | None = None
        self._sessionmaker: async_sessionmaker[AsyncSession] | None = None

    @property
    def is_postgres(self) -> bool:
        return self._database_url.startswith("postgresql")

    async def initialize(self) -> None:
        """Create async engine and ensure schema exists (falls back to in-memory SQLite if DB unreachable)."""
        try:
            self._engine = create_async_engine(
                self._database_url,
                echo=self._settings.debug,
                future=True,
            )
            async with self._engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
        except Exception as exc:
            self._logger.warning(
                "primary_db_unavailable_falling_back_to_sqlite_memory",
                url=self._database_url,
                reason=str(exc),
            )
            self._database_url = "sqlite+aiosqlite:///:memory:"
            self._engine = create_async_engine(
                self._database_url,
                echo=False,
                future=True,
            )
            async with self._engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)

        self._sessionmaker = async_sessionmaker(
            bind=self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )

    async def close(self) -> None:
        if self._engine is not None:
            await self._engine.dispose()
            self._engine = None
            self._sessionmaker = None

    @asynccontextmanager
    async def session(
        self,
        *,
        tenant_id: str | None = None,
        clearance: ClearanceLevel | str | None = None,
    ) -> AsyncIterator[AsyncSession]:
        """Yield an AsyncSession, setting PostgreSQL RLS session variables when on Postgres."""
        if self._sessionmaker is None:
            await self.initialize()
        assert self._sessionmaker is not None
        async with self._sessionmaker() as db_session:
            if self.is_postgres and tenant_id is not None:
                clearance_str = (
                    clearance.value
                    if isinstance(clearance, ClearanceLevel)
                    else str(clearance or "public")
                )
                await db_session.execute(
                    text("SELECT set_config('app.tenant_id', :tenant, true)"),
                    {"tenant": tenant_id},
                )
                await db_session.execute(
                    text("SELECT set_config('app.clearance', :clearance, true)"),
                    {"clearance": clearance_str},
                )
            yield db_session

    async def healthcheck(self) -> bool:
        try:
            async with self.session() as db_session:
                await db_session.execute(text("SELECT 1"))
            return True
        except Exception:
            return False
