"""Ingestion trust boundary (ADR-026): every acquired file is treated as hostile.

The deterministic parts of the boundary are implemented here — size/type limits, an
AV-signature check (EICAR test string), and stripping of active content (JS in PDFs,
open-actions, launch actions, embedded files) — and run *before* bytes reach a parser. The
network-isolated microVM (gVisor/Firecracker) that the parser actually runs inside is the
infra seam: :class:`SandboxedParseRunner` is the boundary object the pipeline calls, and a
real deployment swaps its ``run`` onto a microVM worker without changing callers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# 200 MB default cap; policy grey-literature PDFs are large but not unbounded.
MAX_BYTES = 200 * 1024 * 1024
ALLOWED_MEDIA = frozenset({"application/pdf", "text/plain", "text/html"})

# EICAR standard anti-malware test signature — a benign stand-in for a real AV engine.
_EICAR = rb"X5O!P%@AP[4\PZX54(P^)7CC)7}$EICAR"

# Active-content tokens neutralised in PDF bytes (OWASP LLM05 / ADR-026).
_ACTIVE_TOKENS: tuple[bytes, ...] = (
    b"/JavaScript",
    b"/JS",
    b"/OpenAction",
    b"/AA",
    b"/Launch",
    b"/EmbeddedFile",
)


class MalwareDetected(Exception):
    """Raised when the AV signature check trips — the file never reaches a parser."""


class UnsafeFile(Exception):
    """Raised on a size or media-type limit breach (ADR-026)."""


@dataclass(frozen=True, slots=True)
class SanitizedFile:
    data: bytes
    stripped: tuple[str, ...]


def enforce_limits(data: bytes, media_type: str) -> None:
    if len(data) > MAX_BYTES:
        raise UnsafeFile(f"file exceeds {MAX_BYTES} bytes")
    if media_type not in ALLOWED_MEDIA:
        raise UnsafeFile(f"disallowed media type: {media_type}")


def av_scan(data: bytes) -> None:
    if _EICAR in data:
        raise MalwareDetected("AV signature matched")


def strip_active_content(data: bytes) -> SanitizedFile:
    """Neutralise active-content tokens, recording which were removed."""
    stripped: list[str] = []
    out = data
    for token in _ACTIVE_TOKENS:
        if token in out:
            stripped.append(token.decode("ascii"))
            out = re.sub(re.escape(token), b"/Neutralized", out)
    return SanitizedFile(data=out, stripped=tuple(stripped))


class SandboxedParseRunner:
    """The ADR-026 boundary object: scan → limit → strip → parse inside the sandbox.

    The local default runs the parser in-process; a deployment swaps ``run`` onto a
    network-isolated microVM worker. It asserts the document was rights-tagged first, so the
    trust boundary and the rights-before-exposure rule (ADR-009) are enforced at one gate.
    """

    def run(
        self,
        validated: object,
        parser: object,
        *,
        parse_version: int = 1,
        media_type: str = "application/pdf",
    ) -> object:
        # Imported lazily to avoid a cycle (validate → parse → security).
        from policy_ingest.parse import Parser
        from policy_ingest.validate import ValidatedDocument

        if not isinstance(validated, ValidatedDocument):
            raise TypeError("SandboxedParseRunner.run requires a ValidatedDocument")
        if not validated.rights_tagged:
            raise UnsafeFile("refusing to parse an un-rights-tagged document (ADR-009)")
        if not isinstance(parser, Parser):
            raise TypeError("parser must implement the Parser protocol")

        raw = validated.acquired.raw
        enforce_limits(raw, media_type)
        av_scan(raw)
        sanitized = strip_active_content(raw)
        return parser.parse(
            sanitized.data,
            manifestation_id=validated.manifestation_id,
            parse_version=parse_version,
        )
