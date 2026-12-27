"""Behavioral tests for datetime utilities, version lookup, and audit tickets (Scenarios 04, 05, 07)."""
from __future__ import annotations

from datetime import datetime

from shared.utils import build_audit_ticket, current_utc_timestamp, format_iso_utc, from_epoch_utc


def test_current_utc_timestamp_is_datetime() -> None:
    ts = current_utc_timestamp()
    assert isinstance(ts, datetime)


def test_from_epoch_utc_matches_epoch() -> None:
    ts = from_epoch_utc(0)
    assert ts.year == 1970
    assert ts.month == 1
    assert ts.day == 1


def test_format_iso_utc_returns_iso_string() -> None:
    iso = format_iso_utc(datetime(2026, 1, 2, 3, 4, 5))
    assert iso.startswith("2026-01-02T03:04:05")


def test_build_audit_ticket_shape() -> None:
    ticket = build_audit_ticket(
        customer_name="Jane Demo",
        customer_email="jane@example.com",
        customer_ssn="000-00-0000",
        tags=["migration"],
    )
    assert ticket["customer_email"] == "jane@example.com"
    assert ticket["tags"] == ["migration"]
    assert isinstance(ticket["recorded_at"], str)
