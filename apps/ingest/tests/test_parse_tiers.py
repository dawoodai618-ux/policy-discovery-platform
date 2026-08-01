"""Gate: low-confidence open content escalates; private content stays local (ADR-041)."""

from __future__ import annotations

from collections.abc import Callable

from policy_ingest.acquire import AcquiredDocument
from policy_ingest.parse import ParsedDocument, Parser, tiered_parse
from policy_ingest.security import SandboxedParseRunner
from policy_ingest.validate import ValidatedDocument, validate_and_tag


class RecordingParser:
    """A parse tier that records how many times it was invoked (to prove non-escalation)."""

    def __init__(self, name: str, confidence: float) -> None:
        self.name = name
        self.version = "1"
        self._confidence = confidence
        self.calls = 0

    def parse(self, data: bytes, *, manifestation_id: str, parse_version: int) -> ParsedDocument:
        self.calls += 1
        from policy_ingest.parse import _extract_page

        page = _extract_page(data.decode("utf-8"), 1, manifestation_id)
        return ParsedDocument(
            manifestation_id,
            parse_version,
            self.name,
            self.version,
            "local",
            self._confidence,
            (page,),
        )


def _validated(channel: str, tenant: str, residency: bool) -> ValidatedDocument:
    acq = AcquiredDocument(
        source_url="http://x",
        channel=channel,  # type: ignore[arg-type]
        raw=b"a scanned page whose local parse is low confidence",
        declared_title="doc",
        tenant_scope=tenant,
        residency_bound=residency,
    )
    return validate_and_tag(acq, work_id="w1")


def test_low_confidence_open_content_escalates_to_cloud(make_parser: Callable[..., Parser]) -> None:
    runner = SandboxedParseRunner()
    local = make_parser(confidence=0.2)
    cloud = RecordingParser("cloud", confidence=0.9)

    result = tiered_parse(_validated("open", "shared", False), runner, local, cloud=cloud)
    assert result.tier == "cloud"
    assert cloud.calls == 1


def test_low_confidence_private_content_never_escalates(make_parser: Callable[..., Parser]) -> None:
    runner = SandboxedParseRunner()
    local = make_parser(confidence=0.2)
    cloud = RecordingParser("cloud", confidence=0.9)

    validated = _validated("tenant_private", "tenant-a", True)
    assert validated.is_private
    result = tiered_parse(validated, runner, local, cloud=cloud)
    # Routed to the review queue, and the cloud tier was NEVER called (ADR-041).
    assert result.tier == "review_queue"
    assert cloud.calls == 0


def test_high_confidence_local_does_not_escalate(make_parser: Callable[..., Parser]) -> None:
    runner = SandboxedParseRunner()
    local = make_parser(confidence=0.95)
    cloud = RecordingParser("cloud", confidence=0.9)

    result = tiered_parse(_validated("open", "shared", False), runner, local, cloud=cloud)
    assert result.tier == "local"
    assert cloud.calls == 0
