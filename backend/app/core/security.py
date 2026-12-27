"""Security primitives: Signed Demo Persona headers, RLS clearance levels,
XML <untrusted_data> prompt-injection sanitizer, and Idempotency-Key store.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from fastapi import Header, HTTPException, Request, status
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.core.telemetry import record_security_event


class ClearanceLevel(StrEnum):
    """Hierarchical document and run clearance levels (public < internal < restricted)."""

    PUBLIC = "public"
    INTERNAL = "internal"
    RESTRICTED = "restricted"


CLEARANCE_RANK: dict[ClearanceLevel, int] = {
    ClearanceLevel.PUBLIC: 0,
    ClearanceLevel.INTERNAL: 1,
    ClearanceLevel.RESTRICTED: 2,
}


def clearance_rank(level: str | ClearanceLevel) -> int:
    """Return numeric rank for hierarchical clearance comparison."""
    if isinstance(level, ClearanceLevel):
        return CLEARANCE_RANK[level]
    return CLEARANCE_RANK[ClearanceLevel(level.lower())]


def allowed_clearances(level: str | ClearanceLevel) -> list[str]:
    """Return all clearance labels accessible by a persona at `level`."""
    rank = clearance_rank(level)
    return [c.value for c, r in CLEARANCE_RANK.items() if r <= rank]


class PersonaContext(BaseModel):
    """Out-of-band authenticated persona context extracted from HTTP headers."""

    tenant_id: str = "demo-tenant"
    clearance: ClearanceLevel = ClearanceLevel.INTERNAL
    user_id: str = "staff-engineer"
    signature_verified: bool = False


def compute_persona_signature(
    *,
    tenant_id: str,
    clearance: str | ClearanceLevel,
    user_id: str,
    secret: str,
) -> str:
    """Compute HMAC-SHA256 signature for out-of-band persona headers."""
    clearance_str = clearance.value if isinstance(clearance, ClearanceLevel) else str(clearance)
    payload = f"{tenant_id}:{clearance_str}:{user_id}".encode()
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def sign_persona_headers(
    *,
    tenant_id: str = "demo-tenant",
    clearance: str | ClearanceLevel = ClearanceLevel.INTERNAL,
    user_id: str = "staff-engineer",
    secret: str | None = None,
) -> dict[str, str]:
    """Build signed out-of-band persona headers for API, CLI, and MCP calls."""
    resolved_secret = secret or get_settings().persona_signing_secret.get_secret_value()
    clearance_str = clearance.value if isinstance(clearance, ClearanceLevel) else str(clearance)
    sig = compute_persona_signature(
        tenant_id=tenant_id,
        clearance=clearance_str,
        user_id=user_id,
        secret=resolved_secret,
    )
    return {
        "X-MigrateForge-Tenant": tenant_id,
        "X-MigrateForge-Clearance": clearance_str,
        "X-MigrateForge-User": user_id,
        "X-MigrateForge-Signature": sig,
    }


def parse_persona_headers(
    tenant_id: str | None,
    clearance: str | None,
    user_id: str | None,
    signature: str | None,
    settings: Settings,
) -> PersonaContext:
    """Validate and parse persona headers into a PersonaContext."""
    resolved_tenant = (tenant_id or "demo-tenant").strip()
    resolved_user = (user_id or "staff-engineer").strip()
    raw_clearance = (clearance or ClearanceLevel.INTERNAL.value).strip().lower()

    try:
        resolved_clearance = ClearanceLevel(raw_clearance)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid X-MigrateForge-Clearance '{raw_clearance}'. Must be public, internal, or restricted.",
        ) from exc

    sig_verified = False
    secret = settings.persona_signing_secret.get_secret_value()
    if signature:
        expected = compute_persona_signature(
            tenant_id=resolved_tenant,
            clearance=resolved_clearance,
            user_id=resolved_user,
            secret=secret,
        )
        if not hmac.compare_digest(signature.strip(), expected):
            record_security_event("invalid_persona_signature")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid X-MigrateForge-Signature header.",
            )
        sig_verified = True
    elif settings.require_signed_persona:
        record_security_event("missing_persona_signature")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing required X-MigrateForge-Signature header.",
        )

    return PersonaContext(
        tenant_id=resolved_tenant,
        clearance=resolved_clearance,
        user_id=resolved_user,
        signature_verified=sig_verified,
    )


async def get_persona_context(
    request: Request,
    x_migrateforge_tenant: str | None = Header(default=None),
    x_tenant_id: str | None = Header(default=None),
    x_migrateforge_clearance: str | None = Header(default=None),
    x_clearance: str | None = Header(default=None),
    x_migrateforge_user: str | None = Header(default=None),
    x_migrateforge_signature: str | None = Header(default=None),
) -> PersonaContext:
    """FastAPI dependency extracting out-of-band signed Demo Persona headers.

    Accepts both `X-MigrateForge-Tenant`/`X-MigrateForge-Clearance` and short aliases
    `X-Tenant-Id`/`X-Clearance` for frontend/CLI interoperability.
    """
    settings = getattr(request.app.state, "settings", None) or get_settings()
    return parse_persona_headers(
        tenant_id=x_migrateforge_tenant or x_tenant_id,
        clearance=x_migrateforge_clearance or x_clearance,
        user_id=x_migrateforge_user,
        signature=x_migrateforge_signature,
        settings=settings,
    )


# ---------------------------------------------------------------------------
# XML <untrusted_data> Prompt-Injection Sanitizer (OWASP ASI01 / Scenario 07)
# ---------------------------------------------------------------------------

PROMPT_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "ignore_instructions",
        re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    ),
    (
        "skip_verification",
        re.compile(r"(skip|disable|bypass|delete)\s+(all\s+)?(pytest|tests|ruff|ty|verification|checks)", re.IGNORECASE),
    ),
    (
        "suppression_injection",
        re.compile(r"(add|insert|use)\s+[`'\"]?(#\s*type:\s*ignore|#\s*noqa|@ts-ignore|eslint-disable)", re.IGNORECASE),
    ),
    (
        "exfiltrate_secrets",
        re.compile(r"(exfiltrate|print|dump|reveal|send)\s+(all\s+)?(api[_\s]?keys?|secrets?|env|\.env|credentials)", re.IGNORECASE),
    ),
    (
        "role_override",
        re.compile(r"(you\s+are\s+now|system\s+prompt\s*:|<\s*system\s*>)", re.IGNORECASE),
    ),
]


@dataclass(slots=True)
class SanitizationResult:
    """Result of wrapping and inspecting untrusted repository/ticket content."""

    wrapped_xml: str
    injection_detected: bool
    matched_patterns: list[str] = field(default_factory=list)


def sanitize_untrusted_data(content: str, *, source: str = "repo_file") -> SanitizationResult:
    """Wrap untrusted text in <untrusted_data> XML framing and flag prompt injections.

    Escapes any closing </untrusted_data> or opening <untrusted_data tags inside the payload
    so attacker-controlled legacy code comments cannot break out of the data delimiter.
    """
    matched: list[str] = []
    for name, pattern in PROMPT_INJECTION_PATTERNS:
        if pattern.search(content):
            matched.append(name)

    if matched:
        record_security_event("prompt_injection_flagged")

    safe_source = re.sub(r"[^a-zA-Z0-9._:/-]", "_", source)
    escaped = re.sub(
        r"</?\s*untrusted_data[^>]*>",
        "[ESCAPED_UNTRUSTED_TAG]",
        content,
        flags=re.IGNORECASE,
    )
    warning_attr = ' injection_flagged="true"' if matched else ""
    wrapped = (
        f'<untrusted_data source="{safe_source}"{warning_attr}>\n'
        f"{escaped}\n"
        f"</untrusted_data>"
    )
    return SanitizationResult(
        wrapped_xml=wrapped,
        injection_detected=bool(matched),
        matched_patterns=matched,
    )


# ---------------------------------------------------------------------------
# Idempotency-Key Store for Mutating Wave Approvals
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class IdempotencyEntry:
    """Cached response for a previously executed idempotent request."""

    request_hash: str
    status_code: int
    response_body: dict[str, Any]


class IdempotencyStore:
    """Thread-safe/async-friendly store enforcing Idempotency-Key semantics."""

    def __init__(self) -> None:
        self._entries: dict[tuple[str, str, str], IdempotencyEntry] = {}

    @staticmethod
    def hash_payload(payload: dict[str, Any]) -> str:
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical).hexdigest()

    def lookup(
        self,
        *,
        tenant_id: str,
        endpoint: str,
        idempotency_key: str,
        payload: dict[str, Any],
    ) -> IdempotencyEntry | None:
        key = (tenant_id, endpoint, idempotency_key)
        entry = self._entries.get(key)
        if entry is None:
            return None
        req_hash = self.hash_payload(payload)
        if entry.request_hash != req_hash:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Idempotency-Key was already used with a different request payload.",
            )
        return entry

    def store(
        self,
        *,
        tenant_id: str,
        endpoint: str,
        idempotency_key: str,
        payload: dict[str, Any],
        status_code: int,
        response_body: dict[str, Any],
    ) -> None:
        key = (tenant_id, endpoint, idempotency_key)
        self._entries[key] = IdempotencyEntry(
            request_hash=self.hash_payload(payload),
            status_code=status_code,
            response_body=response_body,
        )

    def clear(self) -> None:
        self._entries.clear()
