"""Gate: rights are attached before any parse artifact or derivative is exposed (ADR-009/012)."""

from __future__ import annotations

import pytest
from policy_ingest.acquire import AcquiredDocument
from policy_ingest.parse import LocalParser
from policy_ingest.security import SandboxedParseRunner, UnsafeFile
from policy_ingest.validate import ValidatedDocument, validate_and_tag


def _acquired(channel: str = "open", tenant: str = "shared") -> AcquiredDocument:
    return AcquiredDocument(
        source_url="http://x/report.pdf",
        channel=channel,  # type: ignore[arg-type]
        raw=b"hello world",
        declared_title="report",
        tenant_scope=tenant,
    )


def test_validate_assigns_canonical_rights_before_parse() -> None:
    validated = validate_and_tag(_acquired(), work_id="w1")
    assert validated.rights_tagged is True
    rights = validated.document.rights
    # The full ADR-012 descriptor is populated — not left to a later stage.
    assert rights.tenant_scope == "shared"
    assert rights.visibility == "full_text"
    assert rights.may_generate_ai_derivative is True
    assert validated.document.channel == "open"


def test_licensed_and_private_are_non_redistributable_by_default() -> None:
    lic = validate_and_tag(_acquired(channel="licensed"), work_id="w1")
    priv = validate_and_tag(_acquired(channel="tenant_private", tenant="tenant-a"), work_id="w1")
    assert lic.document.redistribution_allowed is False
    assert priv.document.redistribution_allowed is False
    assert priv.document.tenant_scope == "tenant-a"


def test_parse_refuses_bytes_that_were_not_rights_tagged() -> None:
    # The sandbox/parse stage accepts ONLY a ValidatedDocument, and refuses one whose
    # rights were not tagged — so a derivative cannot be produced before rights are known.
    runner = SandboxedParseRunner()
    with pytest.raises(TypeError):
        runner.run(_acquired(), LocalParser())  # a raw acquisition, never rights-tagged

    untagged = validate_and_tag(_acquired(), work_id="w1")
    untagged = ValidatedDocument(
        acquired=untagged.acquired,
        document=untagged.document,
        manifestation_id=untagged.manifestation_id,
        content_hash=untagged.content_hash,
        residency_bound=untagged.residency_bound,
        rights_tagged=False,  # simulate a bypass attempt
    )
    with pytest.raises(UnsafeFile):
        runner.run(untagged, LocalParser())
