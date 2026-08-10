"""Repo-root pytest policy: an unavailable live dependency is a *skip*, not a failure.

Tests marked ``live`` (ADR-052/054 and the M7 real-model path) deliberately exercise real vendors
and real infrastructure — a hosted model, a managed Postgres — rather than a double. Those tests
assert **our** behaviour against a real dependency; they do not assert that the dependency is
reachable, funded, or in service. So when the dependency itself is unavailable the honest report
is "not exercised", exactly as the existing ``importorskip`` / missing-``DATABASE_URL`` guards
already report it.

Without this, an expired credential or a paused database turns a green suite red for a reason that
has nothing to do with the code, which is precisely the signal-destroying noise the four release
gates exist to avoid. The deterministic suite is unaffected: it never carries the ``live`` marker,
so a real regression can never be silently downgraded to a skip by this hook.

Only *environmental* signals are matched (below). A live test that reaches the dependency and then
fails an assertion still fails, loudly.
"""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

import pytest

# Substrings identifying "the dependency is not available to us", never "our code is wrong".
# Matched case-insensitively against ``type(exc).__name__: exc``.
_UNAVAILABLE_SIGNALS: tuple[str, ...] = (
    # Hosted-model account/credential state (Anthropic and OpenAI-shaped errors alike).
    "credit balance is too low",
    "authentication_error",
    "permission_error",
    "invalid x-api-key",
    "rate_limit",
    "insufficient_quota",
    "overloaded_error",
    # Database / network reachability. Both POSIX and Windows wordings: a refused connection is
    # "connection refused" on Linux/macOS but "actively refused it" (WinError 10061) on Windows,
    # and matching only the former makes this hook silently useless on the build host.
    "could not translate host name",
    "failed to resolve host",
    "getaddrinfo failed",
    "enotfound",
    "connection refused",
    "actively refused",
    "winerror 10061",
    "unreachable",
    "connection timed out",
    "timeout expired",
    "server closed the connection",
    "too many connections",
)


def _unavailable_reason(exc: BaseException) -> str | None:
    """Return a skip reason if ``exc`` reports an unavailable dependency, else ``None``."""
    text = f"{type(exc).__name__}: {exc}".lower()
    for signal in _UNAVAILABLE_SIGNALS:
        if signal in text:
            return f"live dependency unavailable ({signal}): {type(exc).__name__}"
    return None


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item: pytest.Item) -> Generator[None, Any, Any]:
    try:
        return (yield)
    except Exception as exc:
        if item.get_closest_marker("live") is None:
            raise
        reason = _unavailable_reason(exc)
        if reason is None:
            raise
        pytest.skip(reason)
