"""Runtime configuration for the M1 slice — env-driven, with a tiny .env loader.

No secrets in code (CLAUDE.md). Values come from the environment; if a repo-root ``.env``
exists we load any keys it defines that are not already set.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# claude-opus-4-8 is the version-stamped lead generation model (ADR-019 / CLAUDE.md).
OPUS_MODEL_ID = "claude-opus-4-8"
# claude-haiku-4-5 is the volume tier + default L2 verification judge (ADR-043 / CLAUDE.md).
HAIKU_MODEL_ID = "claude-haiku-4-5"


def load_dotenv(start: Path | None = None) -> None:
    """Populate os.environ from the nearest repo-root .env, without overriding real env."""
    here = (start or Path(__file__).resolve()).parent
    for directory in [here, *here.parents]:
        candidate = directory / ".env"
        if candidate.is_file():
            for raw in candidate.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                os.environ.setdefault(key.strip(), value.strip())
            return


@dataclass(frozen=True, slots=True)
class Settings:
    database_url: str
    anthropic_api_key: str | None
    model_id: str = OPUS_MODEL_ID


def get_settings() -> Settings:
    load_dotenv()
    return Settings(
        database_url=os.environ.get(
            "DATABASE_URL", "postgresql://policy:policy@localhost:5432/policy"
        ),
        anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY") or None,
    )
