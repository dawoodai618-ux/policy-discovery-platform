"""The ingestion trust boundary: limits, AV signature, active-content stripping (ADR-026)."""

from __future__ import annotations

import pytest
from policy_ingest.security import (
    MAX_BYTES,
    MalwareDetected,
    UnsafeFile,
    av_scan,
    enforce_limits,
    strip_active_content,
)


def test_enforce_limits_rejects_oversize_and_wrong_type() -> None:
    with pytest.raises(UnsafeFile):
        enforce_limits(b"x" * (MAX_BYTES + 1), "application/pdf")
    with pytest.raises(UnsafeFile):
        enforce_limits(b"x", "application/x-msdownload")
    enforce_limits(b"x", "application/pdf")  # ok


def test_av_scan_trips_on_eicar_signature() -> None:
    eicar = rb"X5O!P%@AP[4\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
    with pytest.raises(MalwareDetected):
        av_scan(eicar)
    av_scan(b"a perfectly ordinary document")  # ok


def test_strip_active_content_neutralises_pdf_tokens() -> None:
    hostile = b"%PDF-1.7 ... /OpenAction << /S /JavaScript /JS (app.alert('x')) >> /Launch"
    sanitized = strip_active_content(hostile)
    assert b"/JavaScript" not in sanitized.data
    assert b"/OpenAction" not in sanitized.data
    assert b"/Launch" not in sanitized.data
    assert set(sanitized.stripped) >= {"/JavaScript", "/JS", "/OpenAction", "/Launch"}
