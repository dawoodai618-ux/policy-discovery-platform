"""Vercel serverless entry for the API (ADR-059 makes this possible).

A serverless function has a hard size budget, and this API fits inside it only because the
default tier is local *and* dependency-free: the extractive generator is pure Python, L1 is set
logic and L3 is decimal parsing. Nothing in the import graph pulls torch, onnxruntime, psycopg or
an SDK — verified by asserting on `sys.modules` after import — so `requirements.txt` is two
packages and a cold start is fast.

The heavier arms (NLI judge, BGE reranker, Ollama) stay available for hosts with room for weights;
here the tier resolves to `extractive`, which serves grounded, cited, verified answers with an
honest abstention and no model at all.
"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
for _src in (_ROOT / "packages" / "schema" / "src", _ROOT / "apps" / "api" / "src"):
    if str(_src) not in sys.path:
        sys.path.insert(0, str(_src))

from policy_api.http.app import app  # noqa: E402

__all__ = ["app"]
